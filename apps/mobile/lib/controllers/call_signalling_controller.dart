import 'dart:async';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import '../controllers/device_controller.dart';
import '../models/incoming_call_payload.dart';
import '../services/call_service.dart';
import '../services/notification_service.dart';

const MethodChannel _incomingNotifChannel = MethodChannel('com.talkbridge/notifications');

/// Action dispatched when the user taps Answer, Decline, or Open on an Android CallStyle notification.
class CallNotificationAction {
  final String action; // 'answer' | 'decline' | 'open'
  final String callId;
  final String callType; // 'internet' | 'regular_number'
  final String invitationId;

  const CallNotificationAction({
    required this.action,
    required this.callId,
    required this.callType,
    this.invitationId = '',
  });
}

/// Coordinates incoming Mode A (Internet Call) and Mode B (Regular Number DID) signalling by unifying:
/// 1) FCM foreground push notifications ([NotificationService])
/// 2) Authenticated periodic foreground polling ([CallService.fetchPendingInvitations] + [CallService.fetchPendingIncomingPstnCalls])
/// Filters out expired/terminated calls automatically and syncs FCM tokens upon device registration.
class CallSignallingController extends ChangeNotifier {
  final CallService callService;
  final NotificationService notificationService;
  final DeviceController deviceController;
  final Duration pollInterval;
  final bool enablePolling;

  List<CallInvitationDto> _incomingInvitations = const [];
  List<BackendCallSessionDto> _incomingPstnCalls = const [];
  IncomingCallPayload? _lastPushPayload;
  String? _notifiedCallId;
  Timer? _pollTimer;
  StreamSubscription<IncomingCallPayload>? _pushSub;
  StreamSubscription<String>? _tokenRefreshSub;
  final StreamController<CallNotificationAction> _notifActionController =
      StreamController<CallNotificationAction>.broadcast();
  bool _isRefreshing = false;

  CallSignallingController({
    required this.callService,
    required this.notificationService,
    required this.deviceController,
    this.pollInterval = const Duration(seconds: 4),
    this.enablePolling = false,
  });

  List<CallInvitationDto> get incomingInvitations => _incomingInvitations;
  CallInvitationDto? get latestIncomingInvitation =>
      _incomingInvitations.isNotEmpty ? _incomingInvitations.first : null;
  List<BackendCallSessionDto> get incomingPstnCalls => _incomingPstnCalls;
  BackendCallSessionDto? get latestIncomingPstnCall =>
      _incomingPstnCalls.isNotEmpty ? _incomingPstnCalls.first : null;
  IncomingCallPayload? get lastPushPayload => _lastPushPayload;
  Stream<CallNotificationAction> get onNotificationAction => _notifActionController.stream;

  /// Initializes notification listeners, registers/updates FCM token when registered,
  /// and optionally starts foreground invitation polling.
  Future<void> initialize() async {
    await notificationService.initialize();

    _pushSub ??= notificationService.onIncomingCall.listen((payload) {
      _lastPushPayload = payload;
      notifyListeners();
      refreshPendingInvitations();
    });

    _tokenRefreshSub ??= notificationService.onTokenRefresh.listen((newToken) async {
      await _syncPushToken(newToken);
    });

    final token = await notificationService.getToken();
    if (token != null && token.isNotEmpty) {
      await _syncPushToken(token);
    }

    if (enablePolling && _pollTimer == null) {
      _pollTimer = Timer.periodic(pollInterval, (_) {
        refreshPendingInvitations();
      });
    }

    _incomingNotifChannel.setMethodCallHandler((call) async {
      if (call.method == 'onCallNotificationAction') {
        final args = (call.arguments as Map?)?.cast<String, dynamic>();
        _handleNativeActionMap(args);
      }
    });
    try {
      final initial = await _incomingNotifChannel.invokeMapMethod<String, dynamic>(
        'consumePendingCallAction',
      );
      _handleNativeActionMap(initial);
    } catch (_) {
      // Ignore MissingPluginException in non-Android test environments.
    }
  }

  void _handleNativeActionMap(Map<String, dynamic>? args) {
    if (args == null) return;
    final action = args['action']?.toString() ?? '';
    final callId = args['callId']?.toString() ?? '';
    if (action.isEmpty || callId.isEmpty) return;
    final callType = args['callType']?.toString() ?? 'regular_number';
    final invitationId = args['invitationId']?.toString() ?? '';
    _notifActionController.add(
      CallNotificationAction(
        action: action,
        callId: callId,
        callType: callType,
        invitationId: invitationId,
      ),
    );
    // Always refresh authoritative backend state rather than trusting notification intent alone.
    refreshPendingInvitations();
  }

  Future<void> _syncPushToken(String token) async {
    final id = deviceController.identity;
    if (id != null && id.deviceId != null && id.deviceToken != null) {
      await deviceController.registrationService.registerPushToken(
        deviceId: id.deviceId!,
        bearerToken: id.deviceToken!,
        fcmToken: token,
      );
    }
  }

  /// Queries backend for both Mode A (`/v1/internet-calls/invitations/pending`)
  /// and Mode B (`/v1/calls/incoming/pending`) calls, pruning expired/handled entries.
  Future<void> refreshPendingInvitations() async {
    if (!deviceController.isRegistered || _isRefreshing) return;
    _isRefreshing = true;
    try {
      final dto = await callService.fetchPendingInvitations();
      _incomingInvitations = dto.incoming
          .where((inv) => inv.status == 'pending' && !inv.isExpired)
          .toList();

      final pstnPending = await callService.fetchPendingIncomingPstnCalls();
      _incomingPstnCalls = pstnPending
          .where((s) => s.status == 'waiting_for_app' || s.status == 'ringing')
          .toList();

      await _syncIncomingNotification();
      notifyListeners();
    } catch (_) {
      // Non-fatal in transient offline states; keep polling safely.
    } finally {
      _isRefreshing = false;
    }
  }

  Future<void> _syncIncomingNotification() async {
    final latestInternet = latestIncomingInvitation;
    final latestPstn = latestIncomingPstnCall;
    if (latestInternet != null) {
      final id = latestInternet.callSessionId ?? latestInternet.id;
      if (_notifiedCallId != id) {
        _notifiedCallId = id;
        await _invokeShowNotification(
          callerName: latestInternet.callerDisplayName ?? 'TalkBridge Peer',
          callId: id,
          callType: 'internet',
          invitationId: latestInternet.id,
        );
      }
      return;
    }
    if (latestPstn != null) {
      if (_notifiedCallId != latestPstn.id) {
        _notifiedCallId = latestPstn.id;
        await _invokeShowNotification(
          callerName: latestPstn.calleeE164 ?? 'Regular Phone Caller',
          callId: latestPstn.id,
          callType: 'regular_number',
        );
      }
      return;
    }
    if (_notifiedCallId != null) {
      _notifiedCallId = null;
      await _invokeCancelNotification();
    }
  }

  Future<void> _invokeShowNotification({
    required String callerName,
    required String callId,
    required String callType,
    String? invitationId,
  }) async {
    try {
      await _incomingNotifChannel.invokeMethod('showIncomingCallNotification', {
        'callerName': callerName,
        'callId': callId,
        'callType': callType,
        'invitationId': ?invitationId,
      });
    } catch (_) {
      // Ignore MissingPluginException in unit/widget tests or non-Android hosts.
    }
  }

  Future<void> _invokeCancelNotification() async {
    try {
      await _incomingNotifChannel.invokeMethod('cancelIncomingCallNotification');
    } catch (_) {}
  }

  /// Removes a handled Mode A invitation immediately from visible alerts.
  void clearInvitation(String invitationId) {
    _incomingInvitations = _incomingInvitations.where((i) => i.id != invitationId).toList();
    if (_incomingInvitations.isEmpty && _incomingPstnCalls.isEmpty) {
      _notifiedCallId = null;
      _invokeCancelNotification();
    }
    notifyListeners();
  }

  /// Removes a handled Mode B incoming PSTN DID call immediately from visible alerts.
  void clearPstnCall(String callId) {
    _incomingPstnCalls = _incomingPstnCalls.where((s) => s.id != callId).toList();
    if (_incomingInvitations.isEmpty && _incomingPstnCalls.isEmpty) {
      _notifiedCallId = null;
      _invokeCancelNotification();
    }
    notifyListeners();
  }

  @override
  void dispose() {
    _pollTimer?.cancel();
    _pushSub?.cancel();
    _tokenRefreshSub?.cancel();
    _notifActionController.close();
    super.dispose();
  }
}
