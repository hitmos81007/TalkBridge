import 'dart:convert';

/// Represents an incoming telephone-call push notification payload.
/// Conforms strictly to Document 05 & 03 contracts.
class IncomingCallPayload {
  final String callSessionId;
  final String callerE164;
  final String? callerName;
  final String sourceLanguage;
  final String targetLanguage;
  final DateTime timestamp;

  const IncomingCallPayload({
    required this.callSessionId,
    required this.callerE164,
    this.callerName,
    required this.sourceLanguage,
    required this.targetLanguage,
    required this.timestamp,
  });

  /// Forbidden keys that must never be transmitted in push notification signaling metadata.
  static const Set<String> forbiddenKeys = {
    'transcript',
    'caption',
    'audio',
    'text',
    'body',
    'token',
    'device_token',
    'auth_token',
    'secret',
    'password',
  };

  /// Checks whether a push payload contains sensitive or forbidden keys.
  static bool containsSensitiveData(Map<String, dynamic> map) {
    return map.keys.any((k) => forbiddenKeys.contains(k.toLowerCase()));
  }

  factory IncomingCallPayload.fromMap(Map<String, dynamic> map) {
    // Defense-in-depth: Never parse payloads that attempt to leak conversation text or credentials via push
    if (containsSensitiveData(map)) {
      throw ArgumentError(
        'Push notification payload contains forbidden sensitive fields (transcripts or credentials)',
      );
    }

    return IncomingCallPayload(
      callSessionId: map['call_session_id'] as String? ??
          map['callSessionId'] as String? ??
          map['session_id'] as String? ??
          '',
      callerE164: map['caller_e164'] as String? ??
          map['callerE164'] as String? ??
          map['caller_number'] as String? ??
          '',
      callerName: map['caller_name'] as String? ?? map['callerName'] as String?,
      sourceLanguage: map['source_language'] as String? ??
          map['sourceLanguage'] as String? ??
          'ta-IN',
      targetLanguage: map['target_language'] as String? ??
          map['targetLanguage'] as String? ??
          'te-IN',
      timestamp: map['timestamp'] != null
          ? DateTime.tryParse(map['timestamp'].toString()) ?? DateTime.now()
          : DateTime.now(),
    );
  }

  Map<String, dynamic> toMap() => {
        'call_session_id': callSessionId,
        'caller_e164': callerE164,
        if (callerName != null) 'caller_name': callerName,
        'source_language': sourceLanguage,
        'target_language': targetLanguage,
        'timestamp': timestamp.toIso8601String(),
      };

  String toJson() => jsonEncode(toMap());

  factory IncomingCallPayload.fromJson(String source) =>
      IncomingCallPayload.fromMap(jsonDecode(source) as Map<String, dynamic>);
}
