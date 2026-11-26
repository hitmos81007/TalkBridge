import '../controllers/call_controller.dart';

/// Exception raised when a backend call control request fails with a structured HTTP error.
class CallServiceException implements Exception {
  final int statusCode;
  final String message;
  final String? code;

  const CallServiceException(this.statusCode, this.message, {this.code});

  @override
  String toString() => 'CallServiceException($statusCode, $message)';
}

/// LiveKit connection token issued strictly for either caller (-app) or peer (-peer).
class CallTokenDto {
  final String serverUrl;
  final String roomName;
  final String token;
  final int expiresIn;

  const CallTokenDto({
    required this.serverUrl,
    required this.roomName,
    required this.token,
    required this.expiresIn,
  });

  factory CallTokenDto.fromMap(Map<String, dynamic> map) {
    return CallTokenDto(
      serverUrl: map['server_url'] as String,
      roomName: map['room_name'] as String,
      token: map['token'] as String,
      expiresIn: (map['expires_in'] as num?)?.toInt() ?? 900,
    );
  }
}

/// Authoritative backend snapshot of a CallSession.
class BackendCallSessionDto {
  final String id;
  final String callType;
  final String direction;
  final String status;
  final String mode;
  final String myLanguage;
  final String otherLanguage;
  final String? calleeE164;
  final String workerStatus;
  final String? endReason;
  final bool callerConsented;
  final bool peerConsented;

  const BackendCallSessionDto({
    required this.id,
    required this.callType,
    required this.direction,
    required this.status,
    required this.mode,
    required this.myLanguage,
    required this.otherLanguage,
    this.calleeE164,
    this.workerStatus = 'idle',
    this.endReason,
    this.callerConsented = false,
    this.peerConsented = false,
  });

  factory BackendCallSessionDto.fromMap(Map<String, dynamic> map) {
    return BackendCallSessionDto(
      id: map['id'] as String,
      callType: map['call_type'] as String? ?? 'regular_number',
      direction: map['direction'] as String? ?? 'outgoing',
      status: map['status'] as String? ?? 'created',
      mode: map['mode'] as String? ?? 'passthrough',
      myLanguage: map['my_language'] as String? ?? 'ta-IN',
      otherLanguage: map['other_language'] as String? ?? 'te-IN',
      calleeE164: map['callee_e164'] as String?,
      workerStatus: map['worker_status'] as String? ?? 'idle',
      endReason: map['end_reason'] as String?,
      callerConsented: map['consent_notice_at'] != null,
      peerConsented: map['peer_consent_confirmed_at'] != null,
    );
  }
}

/// Pending incoming/outgoing Mode A Internet Call invitation metadata.
class CallInvitationDto {
  final String id;
  final String? callSessionId;
  final String? callerDisplayName;
  final String callerMyLanguage;
  final String callerOtherLanguage;
  final String status;
  final String directionForViewer;
  final DateTime expiresAt;

  const CallInvitationDto({
    required this.id,
    this.callSessionId,
    this.callerDisplayName,
    required this.callerMyLanguage,
    required this.callerOtherLanguage,
    required this.status,
    this.directionForViewer = 'incoming',
    required this.expiresAt,
  });

  bool get isExpired => DateTime.now().toUtc().isAfter(expiresAt.toUtc());

  factory CallInvitationDto.fromMap(Map<String, dynamic> map) {
    return CallInvitationDto(
      id: map['id'] as String,
      callSessionId: map['call_session_id'] as String?,
      callerDisplayName: map['caller_display_name'] as String?,
      callerMyLanguage: map['caller_my_language'] as String? ?? 'ta-IN',
      callerOtherLanguage: map['caller_other_language'] as String? ?? 'te-IN',
      status: map['status'] as String? ?? 'pending',
      directionForViewer: map['direction_for_viewer'] as String? ?? 'incoming',
      expiresAt: DateTime.tryParse(map['expires_at']?.toString() ?? '') ?? DateTime.now(),
    );
  }
}

/// Result returned from initiating an Internet Call invitation.
class InternetInviteResultDto {
  final CallInvitationDto invitation;
  final BackendCallSessionDto session;
  final CallTokenDto? appRoomToken;

  const InternetInviteResultDto({
    required this.invitation,
    required this.session,
    this.appRoomToken,
  });
}

/// Result returned when recipient accepts an Internet Call invitation.
class InternetAcceptResultDto {
  final CallInvitationDto invitation;
  final BackendCallSessionDto session;
  final CallTokenDto peerRoomToken;

  const InternetAcceptResultDto({
    required this.invitation,
    required this.session,
    required this.peerRoomToken,
  });
}

/// Pending invitations snapshot for authenticated polling & push sync.
class PendingInvitationsDto {
  final List<CallInvitationDto> incoming;
  final List<CallInvitationDto> outgoing;
  final BackendCallSessionDto? activeSession;

  const PendingInvitationsDto({
    this.incoming = const [],
    this.outgoing = const [],
    this.activeSession,
  });
}

/// Result returned when recipient accepts an incoming Mode B Regular Number DID call.
class PstnAcceptResultDto {
  final BackendCallSessionDto session;
  final CallTokenDto? appRoomToken;

  const PstnAcceptResultDto({
    required this.session,
    this.appRoomToken,
  });
}

/// Combined consent verification result.
class InternetConsentDto {
  final BackendCallSessionDto session;
  final bool callerConsented;
  final bool peerConsented;
  final bool bothConsented;

  const InternetConsentDto({
    required this.session,
    required this.callerConsented,
    required this.peerConsented,
    required this.bothConsented,
  });
}

/// Backend call control interface supporting both Mode B (PSTN) and Mode A (Internet Call).
abstract class CallService {
  Future<void> startOutgoingCall({
    required String destinationE164,
    required String myLanguage,
    required String otherLanguage,
  });

  Future<void> acceptIncomingCall(String callId);

  Future<void> rejectIncomingCall(String callId);

  Future<void> requestTranslationActivation(String callId);

  Future<void> requestTranslationPause(String callId);

  Future<void> endCall(String callId);

  // Mode A: Internet Call methods
  Future<InternetInviteResultDto> createInternetInvitation({
    required String recipientInviteCode,
    required String myLanguage,
    required String otherLanguage,
  });

  Future<PendingInvitationsDto> fetchPendingInvitations();

  Future<InternetAcceptResultDto> acceptInternetInvitation(String invitationId);

  Future<void> declineInternetInvitation(String invitationId);

  Future<void> cancelInternetInvitation(String invitationId);

  Future<BackendCallSessionDto> confirmWebRtcConnected(String callId);

  Future<InternetConsentDto> submitInternetConsent(String callId, {bool consented = true});

  Future<BackendCallSessionDto> fetchCallSession(String callId, {required String callType});

  Future<BackendCallSessionDto> updateCallMode({
    required String callId,
    required String callType,
    required String mode,
    bool consentNoticePlayed = false,
  });

  Future<void> endDualCall({required String callId, required String callType});

  // Mode B: Incoming PSTN DID call polling & accept with token
  Future<List<BackendCallSessionDto>> fetchPendingIncomingPstnCalls();

  Future<PstnAcceptResultDto> acceptIncomingPstnCall(String callId);
}

/// Honest production fallback before backend/telephony endpoints are wired.
class UnavailableCallService implements CallService {
  static const String _unimplementedMessage =
      'Real-time call control is not configured for this environment.';

  @override
  Future<void> startOutgoingCall({
    required String destinationE164,
    required String myLanguage,
    required String otherLanguage,
  }) async {
    throw UnsupportedError(_unimplementedMessage);
  }

  @override
  Future<void> acceptIncomingCall(String callId) async => throw UnsupportedError(_unimplementedMessage);

  @override
  Future<void> rejectIncomingCall(String callId) async => throw UnsupportedError(_unimplementedMessage);

  @override
  Future<void> requestTranslationActivation(String callId) async => throw UnsupportedError(_unimplementedMessage);

  @override
  Future<void> requestTranslationPause(String callId) async => throw UnsupportedError(_unimplementedMessage);

  @override
  Future<void> endCall(String callId) async => throw UnsupportedError(_unimplementedMessage);

  @override
  Future<InternetInviteResultDto> createInternetInvitation({
    required String recipientInviteCode,
    required String myLanguage,
    required String otherLanguage,
  }) async =>
      throw UnsupportedError(_unimplementedMessage);

  @override
  Future<PendingInvitationsDto> fetchPendingInvitations() async => const PendingInvitationsDto();

  @override
  Future<List<BackendCallSessionDto>> fetchPendingIncomingPstnCalls() async => const [];

  @override
  Future<PstnAcceptResultDto> acceptIncomingPstnCall(String callId) async =>
      throw UnsupportedError(_unimplementedMessage);

  @override
  Future<InternetAcceptResultDto> acceptInternetInvitation(String invitationId) async =>
      throw UnsupportedError(_unimplementedMessage);

  @override
  Future<void> declineInternetInvitation(String invitationId) async => throw UnsupportedError(_unimplementedMessage);

  @override
  Future<void> cancelInternetInvitation(String invitationId) async => throw UnsupportedError(_unimplementedMessage);

  @override
  Future<BackendCallSessionDto> confirmWebRtcConnected(String callId) async =>
      throw UnsupportedError(_unimplementedMessage);

  @override
  Future<InternetConsentDto> submitInternetConsent(String callId, {bool consented = true}) async =>
      throw UnsupportedError(_unimplementedMessage);

  @override
  Future<BackendCallSessionDto> fetchCallSession(String callId, {required String callType}) async =>
      throw UnsupportedError(_unimplementedMessage);

  @override
  Future<BackendCallSessionDto> updateCallMode({
    required String callId,
    required String callType,
    required String mode,
    bool consentNoticePlayed = false,
  }) async =>
      throw UnsupportedError(_unimplementedMessage);

  @override
  Future<void> endDualCall({required String callId, required String callType}) async =>
      throw UnsupportedError(_unimplementedMessage);
}

/// Fake implementation of [CallService] strictly reserved for automated testing.
class FakeCallService implements CallService {
  final CallController controller;
  bool shouldFail = false;
  String failureReason = 'Simulated network failure';
  List<CallInvitationDto> incomingInvitations = [];
  List<BackendCallSessionDto> incomingPstnCalls = [];
  bool requireDualConsentSuccess = true;
  bool workerReady = true;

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
  Future<void> rejectIncomingCall(String callId) async => controller.rejectIncomingCall();

  @override
  Future<void> requestTranslationActivation(String callId) async {
    controller.requestTranslate();
    if (shouldFail || !workerReady) {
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

  @override
  Future<InternetInviteResultDto> createInternetInvitation({
    required String recipientInviteCode,
    required String myLanguage,
    required String otherLanguage,
  }) async {
    if (shouldFail) {
      throw CallServiceException(400, failureReason);
    }
    final inv = CallInvitationDto(
      id: 'inv-fake-1',
      callSessionId: 'call-net-fake-1',
      callerDisplayName: 'Demo User',
      callerMyLanguage: myLanguage,
      callerOtherLanguage: otherLanguage,
      status: 'pending',
      directionForViewer: 'outgoing',
      expiresAt: DateTime.now().add(const Duration(seconds: 60)),
    );
    final sess = BackendCallSessionDto(
      id: 'call-net-fake-1',
      callType: 'internet',
      direction: 'outgoing',
      status: 'waiting_for_app',
      mode: 'passthrough',
      myLanguage: myLanguage,
      otherLanguage: otherLanguage,
    );
    return InternetInviteResultDto(
      invitation: inv,
      session: sess,
      appRoomToken: const CallTokenDto(
        serverUrl: 'wss://test.livekit.cloud',
        roomName: 'tb-call-call-net-fake-1-app',
        token: 'fake-app-jwt',
        expiresIn: 900,
      ),
    );
  }

  @override
  Future<PendingInvitationsDto> fetchPendingInvitations() async {
    return PendingInvitationsDto(incoming: incomingInvitations);
  }

  @override
  Future<List<BackendCallSessionDto>> fetchPendingIncomingPstnCalls() async {
    return incomingPstnCalls;
  }

  @override
  Future<PstnAcceptResultDto> acceptIncomingPstnCall(String callId) async {
    if (shouldFail) {
      throw CallServiceException(503, failureReason);
    }
    final sess = BackendCallSessionDto(
      id: callId,
      callType: 'regular_number',
      direction: 'incoming',
      status: 'connecting',
      mode: 'passthrough',
      myLanguage: 'ta-IN',
      otherLanguage: 'te-IN',
      workerStatus: workerReady ? 'ready' : 'starting',
    );
    controller.acceptIncomingCall();
    controller.syncFromBackend(
      backendStatus: sess.status,
      mode: sess.mode,
      isWorkerReady: workerReady,
    );
    return PstnAcceptResultDto(
      session: sess,
      appRoomToken: const CallTokenDto(
        serverUrl: 'wss://fake.livekit.local',
        roomName: 'tb-call-fake-app',
        token: 'fake-regular-app-token',
        expiresIn: 900,
      ),
    );
  }

  @override
  Future<InternetAcceptResultDto> acceptInternetInvitation(String invitationId) async {
    if (shouldFail) {
      throw CallServiceException(410, failureReason);
    }
    final inv = CallInvitationDto(
      id: invitationId,
      callSessionId: 'call-net-fake-1',
      callerDisplayName: 'Remote Friend',
      callerMyLanguage: 'ta-IN',
      callerOtherLanguage: 'te-IN',
      status: 'accepted',
      directionForViewer: 'incoming',
      expiresAt: DateTime.now().add(const Duration(seconds: 60)),
    );
    final sess = BackendCallSessionDto(
      id: 'call-net-fake-1',
      callType: 'internet',
      direction: 'outgoing',
      status: 'connecting',
      mode: 'passthrough',
      myLanguage: 'ta-IN',
      otherLanguage: 'te-IN',
      workerStatus: workerReady ? 'ready' : 'starting',
    );
    return InternetAcceptResultDto(
      invitation: inv,
      session: sess,
      peerRoomToken: const CallTokenDto(
        serverUrl: 'wss://test.livekit.cloud',
        roomName: 'tb-call-call-net-fake-1-peer',
        token: 'fake-peer-jwt',
        expiresIn: 900,
      ),
    );
  }

  @override
  Future<void> declineInternetInvitation(String invitationId) async {
    incomingInvitations = incomingInvitations.where((i) => i.id != invitationId).toList();
  }

  @override
  Future<void> cancelInternetInvitation(String invitationId) async {}

  @override
  Future<BackendCallSessionDto> confirmWebRtcConnected(String callId) async {
    return BackendCallSessionDto(
      id: callId,
      callType: 'internet',
      direction: 'outgoing',
      status: 'active',
      mode: 'passthrough',
      myLanguage: controller.myLanguage,
      otherLanguage: controller.otherLanguage,
      workerStatus: workerReady ? 'ready' : 'starting',
      callerConsented: true,
      peerConsented: requireDualConsentSuccess,
    );
  }

  @override
  Future<InternetConsentDto> submitInternetConsent(String callId, {bool consented = true}) async {
    final sess = BackendCallSessionDto(
      id: callId,
      callType: 'internet',
      direction: 'outgoing',
      status: 'active',
      mode: 'passthrough',
      myLanguage: controller.myLanguage,
      otherLanguage: controller.otherLanguage,
      workerStatus: workerReady ? 'ready' : 'starting',
      callerConsented: consented,
      peerConsented: requireDualConsentSuccess,
    );
    return InternetConsentDto(
      session: sess,
      callerConsented: consented,
      peerConsented: requireDualConsentSuccess,
      bothConsented: consented && requireDualConsentSuccess,
    );
  }

  @override
  Future<BackendCallSessionDto> fetchCallSession(String callId, {required String callType}) async {
    return BackendCallSessionDto(
      id: callId,
      callType: callType,
      direction: 'outgoing',
      status: 'active',
      mode: controller.isTranslated ? 'translated' : 'passthrough',
      myLanguage: controller.myLanguage,
      otherLanguage: controller.otherLanguage,
      workerStatus: workerReady ? 'ready' : 'starting',
      callerConsented: true,
      peerConsented: requireDualConsentSuccess,
    );
  }

  @override
  Future<BackendCallSessionDto> updateCallMode({
    required String callId,
    required String callType,
    required String mode,
    bool consentNoticePlayed = false,
  }) async {
    if (mode == 'translated' && (!workerReady || !requireDualConsentSuccess)) {
      throw const CallServiceException(503, 'Worker not ready or consent incomplete');
    }
    return BackendCallSessionDto(
      id: callId,
      callType: callType,
      direction: 'outgoing',
      status: 'active',
      mode: mode,
      myLanguage: controller.myLanguage,
      otherLanguage: controller.otherLanguage,
      workerStatus: workerReady ? 'ready' : 'starting',
      callerConsented: true,
      peerConsented: requireDualConsentSuccess,
    );
  }

  @override
  Future<void> endDualCall({required String callId, required String callType}) async {
    await endCall(callId);
  }
}
