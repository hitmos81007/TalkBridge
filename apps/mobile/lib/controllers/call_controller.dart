import 'dart:async';
import 'package:flutter/foundation.dart';
import '../models/call_session.dart';
import '../models/call_state.dart';

/// Authoritative call-state controller managing lifecycle state transitions.
/// Follows Document 03 (App Flow) state machine specifications.
class CallController extends ChangeNotifier {
  CallSession _session;
  Timer? _durationTimer;

  CallController({CallSession? initialSession})
      : _session = initialSession ?? CallSession.idle();

  CallSession get session => _session;
  CallStatus get status => _session.status;
  TranslationMode get translationMode => _session.translationMode;
  CallDirection get direction => _session.direction;
  String get counterpartNumber => _session.counterpartNumber;
  String get myLanguage => _session.myLanguage;
  String get otherLanguage => _session.otherLanguage;
  Duration get duration => _session.duration;
  bool get isPendingOperation => _session.isPendingOperation;
  String? get errorMessage => _session.errorMessage;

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

  @override
  void dispose() {
    _stopDurationTimer();
    super.dispose();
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
    notifyListeners();
    return true;
  }

  /// Authoritative backend acknowledgement: call ended.
  bool onCallEnded({String reason = 'Call ended'}) {
    if (isEnded) return true; // Idempotent
    if (isFailed || isExpired) return false; // Do not resurrect failed or expired call

    _stopDurationTimer();
    _session = _session.copyWith(
      status: CallStatus.ended,
      terminationReason: reason,
      endedAt: DateTime.now(),
      isPendingOperation: false,
    );
    notifyListeners();
    return true;
  }

  /// Call failure event from backend or media engine.
  bool onCallFailed(String errorMessage) {
    if (isFailed) return true; // Idempotent
    if (isEnded || isExpired) return false; // Do not resurrect ended or expired call

    _stopDurationTimer();
    _session = _session.copyWith(
      status: CallStatus.failed,
      errorMessage: errorMessage,
      endedAt: DateTime.now(),
      isPendingOperation: false,
    );
    notifyListeners();
    return true;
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
