/// Authoritative call lifecycle statuses established in Document 03 (App Flow).
enum CallStatus {
  idle,
  requesting,
  ringing,
  waitingForApp,
  connecting,
  connectedPassthrough,
  connectedTranslated,
  ending,
  ended,
  failed,
  expired;

  String get displayName {
    switch (this) {
      case CallStatus.idle:
        return 'Idle';
      case CallStatus.requesting:
        return 'Requesting call...';
      case CallStatus.ringing:
        return 'Ringing...';
      case CallStatus.waitingForApp:
        return 'Incoming call...';
      case CallStatus.connecting:
        return 'Connecting...';
      case CallStatus.connectedPassthrough:
        return 'Connected (Normal Audio)';
      case CallStatus.connectedTranslated:
        return 'Connected (Translation Active)';
      case CallStatus.ending:
        return 'Ending call...';
      case CallStatus.ended:
        return 'Call Ended';
      case CallStatus.failed:
        return 'Call Failed';
      case CallStatus.expired:
        return 'Call Expired';
    }
  }
}

/// Mode of audio translation when a call is connected.
enum TranslationMode {
  passthrough,
  activating,
  translating,
  pausing;

  bool get isActive => this == TranslationMode.translating;
  bool get isPending => this == TranslationMode.activating || this == TranslationMode.pausing;
}

/// Transport path of the call (both share TalkBridge UI, two-room isolation, and Sarvam worker).
enum CallType {
  regularNumber,
  internet;

  String get displayName {
    switch (this) {
      case CallType.regularNumber:
        return 'Regular Number Call';
      case CallType.internet:
        return 'Internet Call';
    }
  }

  String get apiValue {
    switch (this) {
      case CallType.regularNumber:
        return 'regular_number';
      case CallType.internet:
        return 'internet';
    }
  }

  static CallType fromApi(String? value) {
    return value == 'internet' ? CallType.internet : CallType.regularNumber;
  }
}

/// Direction of the telephone call.
enum CallDirection {
  outgoing,
  incoming,
}
