import '../controllers/call_controller.dart';

/// Abstract service boundary for telephone call signalling and session control.
abstract class CallService {
  /// Requests the backend to originate an outgoing call to [destinationE164].
  Future<void> startOutgoingCall({
    required String destinationE164,
    required String myLanguage,
    required String otherLanguage,
  });

  /// Accepts an incoming call leg.
  Future<void> acceptIncomingCall(String callId);

  /// Declines an incoming call leg.
  Future<void> rejectIncomingCall(String callId);

  /// Requests the AI pipeline to switch into interpreted mode.
  Future<void> requestTranslationActivation(String callId);

  /// Requests the AI pipeline to return to normal pass-through audio.
  Future<void> requestTranslationPause(String callId);

  /// Requests the call session to disconnect.
  Future<void> endCall(String callId);
}

/// Production implementation of [CallService] that enforces honest boundary checks.
/// Used in production until LiveKit Cloud and Exotel SIP are integrated in Phases 3-5.
class UnavailableCallService implements CallService {
  const UnavailableCallService();

  static const String _unimplementedMessage =
      'Telephony bridge not configured yet (scheduled for Phases 3-5). TalkBridge does not simulate fake telephone calls.';

  @override
  Future<void> startOutgoingCall({
    required String destinationE164,
    required String myLanguage,
    required String otherLanguage,
  }) async {
    throw UnsupportedError(_unimplementedMessage);
  }

  @override
  Future<void> acceptIncomingCall(String callId) async {
    throw UnsupportedError(_unimplementedMessage);
  }

  @override
  Future<void> rejectIncomingCall(String callId) async {
    throw UnsupportedError(_unimplementedMessage);
  }

  @override
  Future<void> requestTranslationActivation(String callId) async {
    throw UnsupportedError(_unimplementedMessage);
  }

  @override
  Future<void> requestTranslationPause(String callId) async {
    throw UnsupportedError(_unimplementedMessage);
  }

  @override
  Future<void> endCall(String callId) async {
    throw UnsupportedError(_unimplementedMessage);
  }
}

/// Fake implementation of [CallService] strictly reserved for automated testing.
/// The shipped user-facing application must NEVER use this to simulate calls.
class FakeCallService implements CallService {
  final CallController controller;
  bool shouldFail = false;
  String failureReason = 'Simulated network failure';

  FakeCallService({required this.controller});

  @override
  Future<void> startOutgoingCall({
    required String destinationE164,
    required String myLanguage,
    required String otherLanguage,
  }) async {
    if (shouldFail) {
      controller.onCallFailed(failureReason);
      return;
    }
    controller.startOutgoingCall(
      destinationE164: destinationE164,
      myLanguage: myLanguage,
      otherLanguage: otherLanguage,
      callId: 'fake-test-call-123',
    );
  }

  @override
  Future<void> acceptIncomingCall(String callId) async {
    if (shouldFail) {
      controller.onCallFailed(failureReason);
      return;
    }
    controller.acceptIncomingCall();
  }

  @override
  Future<void> rejectIncomingCall(String callId) async {
    controller.rejectIncomingCall();
  }

  @override
  Future<void> requestTranslationActivation(String callId) async {
    controller.requestTranslate();
    if (shouldFail) {
      controller.onTranslationPaused();
      return;
    }
    controller.onTranslationActivated();
  }

  @override
  Future<void> requestTranslationPause(String callId) async {
    controller.requestPauseTranslation();
    controller.onTranslationPaused();
  }

  @override
  Future<void> endCall(String callId) async {
    controller.requestEndCall();
    controller.onCallEnded(reason: 'Disconnected by user');
  }
}
