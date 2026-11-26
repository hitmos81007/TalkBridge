import 'dart:async';
import 'package:flutter/foundation.dart';
import '../controllers/device_controller.dart';
import '../models/incoming_call_payload.dart';
import '../services/call_service.dart';
import '../services/notification_service.dart';

/// Coordinates incoming Mode A Internet Call signalling by unifying:
/// 1) FCM foreground push notifications ([NotificationService])
/// 2) Authenticated periodic foreground polling ([CallService.fetchPendingInvitations])
/// Filters out expired invitations automatically and syncs FCM tokens upon device registration.
class CallSignallingController extends ChangeNotifier {
  final CallService callService;
  final NotificationService notificationService;
  final DeviceController deviceController;
  final Duration pollInterval;
  final bool enablePolling;

  List<CallInvitationDto> _incomingInvitations = const [];
  IncomingCallPayload? _lastPushPayload;
  Timer? _pollTimer;
  StreamSubscription<IncomingCallPayload>? _pushSub;
  StreamSubscription<String>? _tokenRefreshSub;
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
  IncomingCallPayload? get lastPushPayload => _lastPushPayload;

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

  /// Queries backend `/v1/internet-calls/invitations/pending` when registered and removes expired entries.
  Future<void> refreshPendingInvitations() async {
    if (!deviceController.isRegistered || _isRefreshing) return;
    _isRefreshing = true;
    try {
      final dto = await callService.fetchPendingInvitations();
      _incomingInvitations = dto.incoming.where((inv) => inv.status == 'pending' && !inv.isExpired).toList();
      notifyListeners();
    } catch (_) {
      // Non-fatal in transient offline states; keep polling safely.
    } finally {
      _isRefreshing = false;
    }
  }

  /// Removes a handled invitation immediately from visible alerts.
  void clearInvitation(String invitationId) {
    _incomingInvitations = _incomingInvitations.where((i) => i.id != invitationId).toList();
    notifyListeners();
  }

  @override
  void dispose() {
    _pollTimer?.cancel();
    _pushSub?.cancel();
    _tokenRefreshSub?.cancel();
    super.dispose();
  }
}
