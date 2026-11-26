import 'call_state.dart';

/// Immutable representation of an active, pending, or terminated call session.
/// Never stores private credentials, tokens, or audio buffers.
class CallSession {
  final String? callId;
  final String? invitationId;
  final CallType callType;
  final CallDirection direction;
  final String counterpartNumber;
  final String myLanguage;
  final String otherLanguage;
  final CallStatus status;
  final TranslationMode translationMode;
  final DateTime? startedAt;
  final DateTime? connectedAt;
  final DateTime? endedAt;
  final Duration duration;
  final String? errorMessage;
  final String? terminationReason;
  final bool isPendingOperation;
  final bool isDeviceAuthenticated;
  final bool isRoomTokenIssued;
  final bool isWebRtcConnected;
  final bool isPstnRinging;
  final bool isPstnAnswered;
  final bool isWorkerReady;
  final bool isCallerConsented;
  final bool isPeerConsented;
  final bool isSpeakerphoneOn;
  final bool isMicrophoneMuted;

  const CallSession({
    this.callId,
    this.invitationId,
    this.callType = CallType.regularNumber,
    required this.direction,
    required this.counterpartNumber,
    required this.myLanguage,
    required this.otherLanguage,
    this.status = CallStatus.idle,
    this.translationMode = TranslationMode.passthrough,
    this.startedAt,
    this.connectedAt,
    this.endedAt,
    this.duration = Duration.zero,
    this.errorMessage,
    this.terminationReason,
    this.isPendingOperation = false,
    this.isDeviceAuthenticated = false,
    this.isRoomTokenIssued = false,
    this.isWebRtcConnected = false,
    this.isPstnRinging = false,
    this.isPstnAnswered = false,
    this.isWorkerReady = false,
    this.isCallerConsented = false,
    this.isPeerConsented = false,
    this.isSpeakerphoneOn = true,
    this.isMicrophoneMuted = false,
  });

  /// Factory creating an initial idle session.
  factory CallSession.idle() {
    return const CallSession(
      direction: CallDirection.outgoing,
      counterpartNumber: '',
      myLanguage: 'ta-IN',
      otherLanguage: 'te-IN',
      status: CallStatus.idle,
      translationMode: TranslationMode.passthrough,
      isSpeakerphoneOn: true,
      isMicrophoneMuted: false,
    );
  }

  bool get isIdle => status == CallStatus.idle;
  bool get isRequesting => status == CallStatus.requesting;
  bool get isRinging => status == CallStatus.ringing;
  bool get isWaitingForApp => status == CallStatus.waitingForApp;
  bool get isConnecting => status == CallStatus.connecting;
  bool get isConnected =>
      status == CallStatus.connectedPassthrough || status == CallStatus.connectedTranslated;
  bool get isTranslated =>
      status == CallStatus.connectedTranslated || translationMode == TranslationMode.translating;
  bool get isEnding => status == CallStatus.ending;
  bool get isEnded => status == CallStatus.ended;
  bool get isFailed => status == CallStatus.failed;
  bool get isExpired => status == CallStatus.expired;
  bool get isTerminated => isEnded || isFailed || isExpired;
  bool get canEnd => !isIdle && !isTerminated && !isEnding;
  bool get canToggleTranslation => isConnected && !isPendingOperation;

  CallSession copyWith({
    String? callId,
    String? invitationId,
    CallType? callType,
    CallDirection? direction,
    String? counterpartNumber,
    String? myLanguage,
    String? otherLanguage,
    CallStatus? status,
    TranslationMode? translationMode,
    DateTime? startedAt,
    DateTime? connectedAt,
    DateTime? endedAt,
    Duration? duration,
    String? errorMessage,
    String? terminationReason,
    bool? isPendingOperation,
    bool? isDeviceAuthenticated,
    bool? isRoomTokenIssued,
    bool? isWebRtcConnected,
    bool? isPstnRinging,
    bool? isPstnAnswered,
    bool? isWorkerReady,
    bool? isCallerConsented,
    bool? isPeerConsented,
    bool? isSpeakerphoneOn,
    bool? isMicrophoneMuted,
  }) {
    return CallSession(
      callId: callId ?? this.callId,
      invitationId: invitationId ?? this.invitationId,
      callType: callType ?? this.callType,
      direction: direction ?? this.direction,
      counterpartNumber: counterpartNumber ?? this.counterpartNumber,
      myLanguage: myLanguage ?? this.myLanguage,
      otherLanguage: otherLanguage ?? this.otherLanguage,
      status: status ?? this.status,
      translationMode: translationMode ?? this.translationMode,
      startedAt: startedAt ?? this.startedAt,
      connectedAt: connectedAt ?? this.connectedAt,
      endedAt: endedAt ?? this.endedAt,
      duration: duration ?? this.duration,
      errorMessage: errorMessage ?? this.errorMessage,
      terminationReason: terminationReason ?? this.terminationReason,
      isPendingOperation: isPendingOperation ?? this.isPendingOperation,
      isDeviceAuthenticated: isDeviceAuthenticated ?? this.isDeviceAuthenticated,
      isRoomTokenIssued: isRoomTokenIssued ?? this.isRoomTokenIssued,
      isWebRtcConnected: isWebRtcConnected ?? this.isWebRtcConnected,
      isPstnRinging: isPstnRinging ?? this.isPstnRinging,
      isPstnAnswered: isPstnAnswered ?? this.isPstnAnswered,
      isWorkerReady: isWorkerReady ?? this.isWorkerReady,
      isCallerConsented: isCallerConsented ?? this.isCallerConsented,
      isPeerConsented: isPeerConsented ?? this.isPeerConsented,
      isSpeakerphoneOn: isSpeakerphoneOn ?? this.isSpeakerphoneOn,
      isMicrophoneMuted: isMicrophoneMuted ?? this.isMicrophoneMuted,
    );
  }

  @override
  bool operator ==(Object other) {
    if (identical(this, other)) return true;
    return other is CallSession &&
        other.callId == callId &&
        other.direction == direction &&
        other.counterpartNumber == counterpartNumber &&
        other.myLanguage == myLanguage &&
        other.otherLanguage == otherLanguage &&
        other.status == status &&
        other.translationMode == translationMode &&
        other.isPendingOperation == isPendingOperation &&
        other.errorMessage == errorMessage;
  }

  @override
  int get hashCode => Object.hash(
        callId,
        direction,
        counterpartNumber,
        myLanguage,
        otherLanguage,
        status,
        translationMode,
        isPendingOperation,
        errorMessage,
      );

  @override
  String toString() {
    return 'CallSession(id: $callId, status: $status, mode: $translationMode, counterpart: $counterpartNumber)';
  }
}
