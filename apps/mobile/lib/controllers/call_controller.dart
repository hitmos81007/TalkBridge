import 'dart:async';
import 'package:flutter/foundation.dart';
import '../db/transcript_database.dart';
import '../models/call_session.dart';
import '../models/call_state.dart';
import '../models/caption_event.dart';
import '../services/livekit_service.dart';
import '../services/permission_service.dart';

/// Authoritative call-state controller managing lifecycle state transitions.
/// Follows Document 03 (App Flow) state machine specifications.
/// Distinguishes WebRTC transport connectivity from authoritative PSTN answer events.
class CallController extends ChangeNotifier {
  CallSession _session;
  Timer? _durationTimer;
  final LiveKitConnectionService? liveKitService;
  final PermissionService? permissionService;
  final TranscriptRepository? transcriptRepository;
  final bool Function()? shouldPersistTranscripts;
  void Function(String callId)? onLocalWebRtcConnected;
  bool _isReconnecting = false;
  StreamSubscription<RoomConnectionState>? _liveKitSub;
  StreamSubscription<bool>? _micSub;
  StreamSubscription<bool>? _speakerSub;
  StreamSubscription<CaptionEntry>? _captionSub;
  StreamSubscription<WorkerStatusDataEvent>? _workerStatusSub;
  final List<CaptionEntry> _captions = [];

  CallController({
    CallSession? initialSession,
    this.liveKitService,
    this.permissionService,
    this.transcriptRepository,
    this.shouldPersistTranscripts,
    this.onLocalWebRtcConnected,
  }) : _session = initialSession ?? CallSession.idle() {
    _initLiveKitListeners();
  }

  void _initLiveKitListeners() {
    if (liveKitService == null) return;

    _liveKitSub = liveKitService!.connectionStateStream.listen((state) {
      if (isTerminated) return;
      switch (state) {
        case RoomConnectionState.connecting:
          if (!(_session.callType == CallType.internet && _session.status == CallStatus.waitingForApp)) {
            onWebRtcConnecting();
          }
          break;
        case RoomConnectionState.connected:
          onWebRtcConnected();
          if (_session.callId != null && _session.callId!.isNotEmpty) {
            onLocalWebRtcConnected?.call(_session.callId!);
          }
          break;
        case RoomConnectionState.reconnecting:
          onWebRtcReconnecting();
          break;
        case RoomConnectionState.disconnected:
          if (isConnected || isConnecting) {
            onCallEnded(reason: 'LiveKit disconnected');
          }
          break;
      }
    });

    _micSub = liveKitService!.microphoneStateStream.listen((enabled) {
      if (isTerminated) return;
      _session = _session.copyWith(isMicrophoneMuted: !enabled);
      notifyListeners();
    });

    _speakerSub = liveKitService!.speakerphoneStateStream.listen((enabled) {
      if (isTerminated) return;
      _session = _session.copyWith(isSpeakerphoneOn: enabled);
      notifyListeners();
    });

    _captionSub = liveKitService!.captionStream.listen((caption) {
      if (isTerminated) return;
      // Scoped strictly to the active call session to reject stale turns
      if (_session.callId != null &&
          _session.callId!.isNotEmpty &&
          caption.sessionId.isNotEmpty &&
          caption.sessionId != _session.callId) {
        return;
      }
      final existingIndex = _captions.indexWhere((c) => c.utteranceId == caption.utteranceId);
      if (existingIndex >= 0) {
        _captions[existingIndex] = caption;
      } else {
        _captions.add(caption);
        if (_captions.length > 50) {
          _captions.removeAt(0);
        }
      }
      if (caption.isFinal) {
        _persistFinalCaption(caption);
      }
      notifyListeners();
    });

    _workerStatusSub = liveKitService!.workerStatusStream.listen((event) {
      if (isTerminated) return;
      if (_session.callId != null &&
          _session.callId!.isNotEmpty &&
          event.sessionId.isNotEmpty &&
          event.sessionId != _session.callId) {
        return;
      }
      if (event.workerState.isNotEmpty) {
        _session = _session.copyWith(
          isWorkerReady: event.workerState.startsWith('ready'),
        );
        notifyListeners();
      }
    });
  }

  List<CaptionEntry> get captions => List.unmodifiable(_captions);
  bool get isReconnecting => _isReconnecting;

  CallSession get session => _session;
  CallType get callType => _session.callType;
  CallStatus get status => _session.status;
  TranslationMode get translationMode => _session.translationMode;
  CallDirection get direction => _session.direction;
  String get counterpartNumber => _session.counterpartNumber;
  String get myLanguage => _session.myLanguage;
  String get otherLanguage => _session.otherLanguage;
  Duration get duration => _session.duration;
  bool get isPendingOperation => _session.isPendingOperation;
  String? get errorMessage => _session.errorMessage;
  bool get isCallerConsented => _session.isCallerConsented;
  bool get isPeerConsented => _session.isPeerConsented;
  bool get hasBothConsented => _session.callType == CallType.internet
      ? (_session.isCallerConsented && _session.isPeerConsented)
      : _session.isCallerConsented;

  bool get isIdle => _session.isIdle;
  bool get isRequesting => _session.isRequesting;
  bool get isRinging => _session.isRinging;
  bool get isWaitingForApp => _session.isWaitingForApp;
  bool get isConnecting => _session.isConnecting;
  bool get isConnected => _session.isConnected;
  bool get isTranslated => _session.isTranslated;
  bool get isEnding => _session.isEnding;
  bool get isEnded => _session.isEnded;
  bool get isFailed => _session.isFailed;
  bool get isExpired => _session.isExpired;
  bool get isTerminated => _session.isTerminated;

  // Independent transport progress flags
  bool get isDeviceAuthenticated => _session.isDeviceAuthenticated;
  bool get isRoomTokenIssued => _session.isRoomTokenIssued;
  bool get isWebRtcConnected => _session.isWebRtcConnected;
  bool get isPstnRinging => _session.isPstnRinging;
  bool get isPstnAnswered => _session.isPstnAnswered;
  bool get isWorkerReady => _session.isWorkerReady;
  bool get isSpeakerphoneOn => _session.isSpeakerphoneOn;
  bool get isMicrophoneMuted => _session.isMicrophoneMuted;

  @override
  void dispose() {
    _stopDurationTimer();
    _liveKitSub?.cancel();
    _micSub?.cancel();
    _speakerSub?.cancel();
    _captionSub?.cancel();
    _workerStatusSub?.cancel();
    _captions.clear();
    super.dispose();
  }

  /// 1. Device authenticated signal
  void onDeviceAuthenticated() {
    if (isTerminated) return;
    _session = _session.copyWith(isDeviceAuthenticated: true);
    notifyListeners();
  }

  /// 2. Room token issued signal.
  /// Asynchronously joins the isolated media room and handles connection errors explicitly.
  Future<void> onRoomTokenIssued({String? serverUrl, String? roomToken}) async {
    if (isTerminated) return;
    _session = _session.copyWith(isRoomTokenIssued: true);
    notifyListeners();

    if (liveKitService != null && serverUrl != null && roomToken != null) {
      try {
        await liveKitService!.connect(serverUrl: serverUrl, roomToken: roomToken);
      } catch (err) {
        if (!isTerminated) {
          onCallFailed('Failed to establish LiveKit media connection: $err');
        }
      }
    }
  }

  /// 3. WebRTC handshake initiated
  bool onWebRtcConnecting() {
    if (isTerminated) return false;
    _session = _session.copyWith(status: CallStatus.connecting);
    notifyListeners();
    return true;
  }

  /// 4. WebRTC media room connected.
  /// NOTE: This marks WebRTC transport ready, but DOES NOT confirm that PSTN leg is answered!
  bool onWebRtcConnected() {
    if (isTerminated) return false;
    _isReconnecting = false;
    _session = _session.copyWith(isWebRtcConnected: true);
    notifyListeners();

    if (liveKitService != null && permissionService != null) {
      liveKitService!.publishMicrophone(permissionService: permissionService!);
    }
    return true;
  }

  /// Reconnection state handling (e.g. Wi-Fi to cellular handoff)
  void onWebRtcReconnecting() {
    if (isTerminated) return;
    _isReconnecting = true;
    notifyListeners();
  }

  /// 5. PSTN participant ringing
  bool onPstnRinging() {
    if (isTerminated) return false;
    _session = _session.copyWith(
      isPstnRinging: true,
      status: CallStatus.ringing,
    );
    notifyListeners();
    return true;
  }

  /// 6. PSTN call answered (Authoritative backend/telephony event)
  bool onPstnAnswered({String? callId}) {
    if (isTerminated) return false;
    _session = _session.copyWith(isPstnAnswered: true);
    notifyListeners();
    return onConnectedPassthrough(callId: callId);
  }

  /// 7. Translation worker ready signal
  void onWorkerReady() {
    if (isTerminated) return;
    _session = _session.copyWith(isWorkerReady: true);
    notifyListeners();
  }

  /// 8. Translation mode confirmed
  void onTranslationModeConfirmed(TranslationMode mode) {
    if (isTerminated || !isConnected) return;
    if (mode == TranslationMode.translating) {
      onTranslationActivated();
    } else {
      onTranslationPaused();
    }
  }

  /// Toggles local microphone mute/unmute
  Future<void> toggleMicrophone() async {
    final newMute = !_session.isMicrophoneMuted;
    _session = _session.copyWith(isMicrophoneMuted: newMute);
    notifyListeners();
    if (liveKitService != null) {
      await liveKitService!.setMicrophoneEnabled(!newMute);
    }
  }

  /// Toggles speakerphone vs earpiece routing
  Future<void> toggleSpeakerphone() async {
    final newSpeaker = !_session.isSpeakerphoneOn;
    _session = _session.copyWith(isSpeakerphoneOn: newSpeaker);
    notifyListeners();
    if (liveKitService != null) {
      await liveKitService!.setSpeakerphoneEnabled(newSpeaker);
    }
  }

  /// Initiates an outgoing call request.
  bool startOutgoingCall({
    required String destinationE164,
    required String myLanguage,
    required String otherLanguage,
    String? callId,
  }) {
    if (!isIdle && !isTerminated) {
      // Cannot start call while another is active or pending
      return false;
    }

    _stopDurationTimer();
    _session = CallSession(
      callId: callId,
      callType: CallType.regularNumber,
      direction: CallDirection.outgoing,
      counterpartNumber: destinationE164,
      myLanguage: myLanguage,
      otherLanguage: otherLanguage,
      status: CallStatus.requesting,
      translationMode: TranslationMode.passthrough,
      startedAt: DateTime.now(),
    );
    notifyListeners();
    return true;
  }

  /// Starts an outgoing Mode A Internet Call waiting for peer acceptance.
  bool startInternetOutgoingCall({
    required String invitationId,
    required String callId,
    required String peerLabel,
    required String myLanguage,
    required String otherLanguage,
    String? serverUrl,
    String? roomToken,
  }) {
    if (!isIdle && !isTerminated) {
      return false;
    }
    _stopDurationTimer();
    _session = CallSession(
      callId: callId,
      invitationId: invitationId,
      callType: CallType.internet,
      direction: CallDirection.outgoing,
      counterpartNumber: peerLabel,
      myLanguage: myLanguage,
      otherLanguage: otherLanguage,
      status: CallStatus.waitingForApp,
      translationMode: TranslationMode.passthrough,
      startedAt: DateTime.now(),
      isDeviceAuthenticated: true,
    );
    notifyListeners();

    if (serverUrl != null && roomToken != null) {
      onRoomTokenIssued(serverUrl: serverUrl, roomToken: roomToken);
    }
    return true;
  }

  /// Registers an incoming Mode A Internet Call awaiting user Accept/Decline.
  bool onIncomingInternetCall({
    required String invitationId,
    required String callId,
    required String callerLabel,
    required String myLanguage,
    required String otherLanguage,
  }) {
    if (!isIdle && !isTerminated) {
      return false;
    }
    _stopDurationTimer();
    _session = CallSession(
      callId: callId,
      invitationId: invitationId,
      callType: CallType.internet,
      direction: CallDirection.incoming,
      counterpartNumber: callerLabel,
      myLanguage: myLanguage,
      otherLanguage: otherLanguage,
      status: CallStatus.waitingForApp,
      translationMode: TranslationMode.passthrough,
      startedAt: DateTime.now(),
      isDeviceAuthenticated: true,
    );
    notifyListeners();
    return true;
  }

  /// Applies authoritative backend CallSession snapshot to local UI state.
  void syncFromBackend({
    required String backendStatus,
    required String mode,
    bool isWorkerReady = false,
    bool callerConsented = false,
    bool peerConsented = false,
    String? endReason,
  }) {
    if (isTerminated) return;

    _session = _session.copyWith(
      isWorkerReady: isWorkerReady || _session.isWorkerReady,
      isCallerConsented: callerConsented || _session.isCallerConsented,
      isPeerConsented: peerConsented || _session.isPeerConsented,
    );

    switch (backendStatus) {
      case 'waiting_for_app':
        notifyListeners();
        break;
      case 'ringing':
        onRinging();
        break;
      case 'connecting':
        if (_session.status != CallStatus.connecting) {
          onConnecting();
        } else {
          notifyListeners();
        }
        break;
      case 'active':
        if (!isConnected) {
          onConnectedPassthrough(callId: _session.callId);
        }
        if (mode == 'translated') {
          onTranslationActivated();
        } else if (_session.status == CallStatus.connectedTranslated) {
          onTranslationPaused();
        } else {
          notifyListeners();
        }
        break;
      case 'ended':
        onCallEnded(reason: endReason ?? 'Call ended');
        break;
      case 'failed':
        onCallFailed(endReason ?? 'Call failed');
        break;
      case 'expired':
        onCallExpired();
        break;
    }
  }

  /// Transitions to ringing once Exotel / SIP trunk acknowledges origination.
  bool onRinging() {
    if (isTerminated || status != CallStatus.requesting) {
      return false;
    }
    _session = _session.copyWith(status: CallStatus.ringing);
    notifyListeners();
    return true;
  }

  /// Transitions to connecting once SIP or WebRTC media handshake begins.
  bool onConnecting() {
    if (isTerminated ||
        (status != CallStatus.requesting &&
            status != CallStatus.ringing &&
            status != CallStatus.waitingForApp)) {
      return false;
    }
    _session = _session.copyWith(status: CallStatus.connecting);
    notifyListeners();
    return true;
  }

  /// Authoritative backend acknowledgement: participant answered in pass-through mode.
  bool onConnectedPassthrough({String? callId}) {
    if (isTerminated ||
        (status != CallStatus.connecting &&
            status != CallStatus.ringing &&
            status != CallStatus.requesting &&
            status != CallStatus.waitingForApp &&
            status != CallStatus.connectedTranslated &&
            status != CallStatus.connectedPassthrough)) {
      return false;
    }

    final now = DateTime.now();
    final connectedTime = _session.connectedAt ?? now;

    _session = _session.copyWith(
      callId: callId ?? _session.callId,
      status: CallStatus.connectedPassthrough,
      translationMode: TranslationMode.passthrough,
      connectedAt: connectedTime,
      isPendingOperation: false,
      errorMessage: null,
    );

    _startDurationTimer();
    notifyListeners();
    return true;
  }

  /// Requests translation activation. Optimistically shows pending state only.
  bool requestTranslate() {
    if (status != CallStatus.connectedPassthrough || isPendingOperation) {
      return false;
    }
    _session = _session.copyWith(
      translationMode: TranslationMode.activating,
      isPendingOperation: true,
    );
    notifyListeners();
    return true;
  }

  /// Authoritative backend acknowledgement: translation pipeline is active.
  bool onTranslationActivated() {
    if (isTerminated || !isConnected) {
      return false;
    }
    _session = _session.copyWith(
      status: CallStatus.connectedTranslated,
      translationMode: TranslationMode.translating,
      isPendingOperation: false,
    );
    notifyListeners();
    return true;
  }

  /// Requests pausing translation (returning to normal audio). Shows pending state only.
  bool requestPauseTranslation() {
    if (status != CallStatus.connectedTranslated || isPendingOperation) {
      return false;
    }
    _session = _session.copyWith(
      translationMode: TranslationMode.pausing,
      isPendingOperation: true,
    );
    notifyListeners();
    return true;
  }

  /// Authoritative backend acknowledgement: translation paused, returned to normal audio.
  bool onTranslationPaused() {
    if (isTerminated || !isConnected) {
      return false;
    }
    _session = _session.copyWith(
      status: CallStatus.connectedPassthrough,
      translationMode: TranslationMode.passthrough,
      isPendingOperation: false,
    );
    notifyListeners();
    return true;
  }

  /// Registers an incoming call event from backend / FCM.
  bool onIncomingCall({
    required String callId,
    required String callerNumber,
    required String myLanguage,
    required String otherLanguage,
  }) {
    if (!isIdle && !isTerminated) {
      return false;
    }

    _stopDurationTimer();
    _session = CallSession(
      callId: callId,
      direction: CallDirection.incoming,
      counterpartNumber: callerNumber,
      myLanguage: myLanguage,
      otherLanguage: otherLanguage,
      status: CallStatus.waitingForApp,
      translationMode: TranslationMode.passthrough,
      startedAt: DateTime.now(),
    );
    notifyListeners();
    return true;
  }

  /// User accepts incoming call.
  bool acceptIncomingCall() {
    if (status != CallStatus.waitingForApp) {
      return false;
    }
    _session = _session.copyWith(status: CallStatus.connecting);
    notifyListeners();
    return true;
  }

  /// User declines incoming call.
  bool rejectIncomingCall({String reason = 'Declined by user'}) {
    if (status != CallStatus.waitingForApp) {
      return false;
    }
    _session = _session.copyWith(
      status: CallStatus.ended,
      terminationReason: reason,
      endedAt: DateTime.now(),
    );
    notifyListeners();
    return true;
  }

  /// Incoming call invitation expired before answer.
  bool onCallExpired() {
    if (isTerminated || (status != CallStatus.waitingForApp && status != CallStatus.requesting && status != CallStatus.ringing)) {
      return false;
    }
    _stopDurationTimer();
    _session = _session.copyWith(
      status: CallStatus.expired,
      terminationReason: 'Call invitation expired',
      endedAt: DateTime.now(),
      isPendingOperation: false,
    );
    notifyListeners();
    return true;
  }

  /// User requests disconnect.
  bool requestEndCall() {
    if (isIdle || isTerminated || status == CallStatus.ending) {
      return false;
    }
    _session = _session.copyWith(
      status: CallStatus.ending,
      isPendingOperation: true,
    );
    liveKitService?.disconnect();
    notifyListeners();
    return true;
  }

  /// Authoritative backend acknowledgement: call ended.
  bool onCallEnded({String reason = 'Call ended'}) {
    if (isEnded) return true; // Idempotent
    if (isFailed || isExpired) return false; // Do not resurrect failed or expired call

    _isReconnecting = false;
    _stopDurationTimer();
    liveKitService?.disconnect();
    _session = _session.copyWith(
      status: CallStatus.ended,
      terminationReason: reason,
      endedAt: DateTime.now(),
      isPendingOperation: false,
    );
    _persistCallSummary();
    notifyListeners();
    return true;
  }

  /// Call failure event from backend or media engine.
  bool onCallFailed(String errorMessage) {
    if (isFailed) return true; // Idempotent
    if (isEnded || isExpired) return false; // Do not resurrect ended or expired call

    _isReconnecting = false;
    _stopDurationTimer();
    liveKitService?.disconnect();
    _session = _session.copyWith(
      status: CallStatus.failed,
      errorMessage: errorMessage,
      endedAt: DateTime.now(),
      isPendingOperation: false,
    );
    _persistCallSummary();
    notifyListeners();
    return true;
  }

  Future<void> _persistCallSummary() async {
    final repo = transcriptRepository;
    final callId = _session.callId;
    if (repo == null || callId == null || callId.isEmpty) return;
    if (shouldPersistTranscripts != null && !shouldPersistTranscripts!()) return;
    await repo.upsertCallRecord(
      CallTranscriptRecord(
        callId: callId,
        counterpartLabel: _session.counterpartNumber,
        callType: _session.callType.apiValue,
        direction: _session.direction.name,
        myLanguage: _session.myLanguage,
        otherLanguage: _session.otherLanguage,
        startedAt: _session.startedAt ?? DateTime.now(),
        endedAt: _session.endedAt,
        durationSeconds: _session.duration.inSeconds,
      ),
    );
  }

  Future<void> _persistFinalCaption(CaptionEntry caption) async {
    final repo = transcriptRepository;
    final callId = _session.callId;
    if (repo == null || callId == null || callId.isEmpty) return;
    if (shouldPersistTranscripts != null && !shouldPersistTranscripts!()) return;
    await repo.upsertCallRecord(
      CallTranscriptRecord(
        callId: callId,
        counterpartLabel: _session.counterpartNumber,
        callType: _session.callType.apiValue,
        direction: _session.direction.name,
        myLanguage: _session.myLanguage,
        otherLanguage: _session.otherLanguage,
        startedAt: _session.startedAt ?? DateTime.now(),
        endedAt: _session.endedAt,
        durationSeconds: _session.duration.inSeconds,
      ),
    );
    await repo.saveFinalUtterance(
      TranscriptEntryRecord(
        utteranceId: caption.utteranceId,
        callId: callId,
        direction: caption.direction,
        sourceLanguage: caption.sourceLanguage,
        targetLanguage: caption.targetLanguage,
        sourceText: caption.sourceText,
        translatedText: caption.translatedText,
        createdAt: caption.receivedAt,
      ),
    );
  }

  /// Resets controller back to idle after call termination.
  bool reset() {
    if (!isTerminated && !isIdle) {
      return false;
    }
    _stopDurationTimer();
    _session = CallSession.idle();
    notifyListeners();
    return true;
  }

  void _startDurationTimer() {
    _stopDurationTimer();
    _durationTimer = Timer.periodic(const Duration(seconds: 1), (_) {
      if (isConnected && _session.connectedAt != null) {
        final elapsed = DateTime.now().difference(_session.connectedAt!);
        _session = _session.copyWith(duration: elapsed);
        notifyListeners();
      }
    });
  }

  void _stopDurationTimer() {
    _durationTimer?.cancel();
    _durationTimer = null;
  }
}
