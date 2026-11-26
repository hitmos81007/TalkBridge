/// Ephemeral live caption or worker status packet delivered over LiveKit data channels
/// (topic `tb.captions` or `tb.worker_status`). Never persisted to PostgreSQL or logs.
class CaptionEntry {
  final String sessionId;
  final int seq;
  final String utteranceId;
  final String direction;
  final String sourceLanguage;
  final String targetLanguage;
  final String sourceText;
  final String translatedText;
  final bool isFinal;
  final DateTime receivedAt;

  const CaptionEntry({
    required this.sessionId,
    required this.seq,
    required this.utteranceId,
    required this.direction,
    required this.sourceLanguage,
    required this.targetLanguage,
    required this.sourceText,
    required this.translatedText,
    required this.isFinal,
    required this.receivedAt,
  });

  bool get isCallerSpeaking => direction == 'app_to_pstn' || direction == 'app_to_other';

  static CaptionEntry? tryParseJson(Map<String, dynamic> map) {
    if (map['type'] != 'caption') return null;
    final sessionId = map['session_id']?.toString();
    final utteranceId = map['utterance_id']?.toString();
    if (sessionId == null || sessionId.isEmpty || utteranceId == null || utteranceId.isEmpty) {
      return null;
    }
    return CaptionEntry(
      sessionId: sessionId,
      seq: (map['seq'] is num) ? (map['seq'] as num).toInt() : 0,
      utteranceId: utteranceId,
      direction: map['direction']?.toString() ?? 'app_to_pstn',
      sourceLanguage: map['source_language']?.toString() ?? '',
      targetLanguage: map['target_language']?.toString() ?? '',
      sourceText: map['source_text']?.toString() ?? '',
      translatedText: map['translated_text']?.toString() ?? '',
      isFinal: map['is_final'] == true,
      receivedAt: DateTime.now(),
    );
  }
}

/// Real-time worker status update received via LiveKit `tb.worker_status` data channel.
class WorkerStatusDataEvent {
  final String sessionId;
  final int seq;
  final String workerState;
  final String activeMode;

  const WorkerStatusDataEvent({
    required this.sessionId,
    required this.seq,
    required this.workerState,
    required this.activeMode,
  });

  static WorkerStatusDataEvent? tryParseJson(Map<String, dynamic> map) {
    if (map['type'] != 'worker_status') return null;
    final sessionId = map['session_id']?.toString();
    if (sessionId == null || sessionId.isEmpty) return null;
    return WorkerStatusDataEvent(
      sessionId: sessionId,
      seq: (map['seq'] is num) ? (map['seq'] as num).toInt() : 0,
      workerState: map['worker_state']?.toString() ?? '',
      activeMode: map['active_mode']?.toString() ?? 'passthrough',
    );
  }
}
