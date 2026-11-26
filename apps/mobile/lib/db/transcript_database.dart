import 'dart:async';
import 'package:path/path.dart' as p;
import 'package:sqflite/sqflite.dart';

/// Persisted call summary metadata stored strictly on-device.
class CallTranscriptRecord {
  final String callId;
  final String counterpartLabel;
  final String callType;
  final String direction;
  final String myLanguage;
  final String otherLanguage;
  final DateTime startedAt;
  final DateTime? endedAt;
  final int durationSeconds;
  final List<TranscriptEntryRecord> entries;

  const CallTranscriptRecord({
    required this.callId,
    required this.counterpartLabel,
    required this.callType,
    required this.direction,
    required this.myLanguage,
    required this.otherLanguage,
    required this.startedAt,
    this.endedAt,
    this.durationSeconds = 0,
    this.entries = const [],
  });

  CallTranscriptRecord copyWith({
    DateTime? endedAt,
    int? durationSeconds,
    List<TranscriptEntryRecord>? entries,
  }) {
    return CallTranscriptRecord(
      callId: callId,
      counterpartLabel: counterpartLabel,
      callType: callType,
      direction: direction,
      myLanguage: myLanguage,
      otherLanguage: otherLanguage,
      startedAt: startedAt,
      endedAt: endedAt ?? this.endedAt,
      durationSeconds: durationSeconds ?? this.durationSeconds,
      entries: entries ?? this.entries,
    );
  }
}

/// Persisted finalized utterance line stored strictly on-device.
class TranscriptEntryRecord {
  final String utteranceId;
  final String callId;
  final String direction;
  final String sourceLanguage;
  final String targetLanguage;
  final String sourceText;
  final String translatedText;
  final DateTime createdAt;

  const TranscriptEntryRecord({
    required this.utteranceId,
    required this.callId,
    required this.direction,
    required this.sourceLanguage,
    required this.targetLanguage,
    required this.sourceText,
    required this.translatedText,
    required this.createdAt,
  });

  bool get isCallerSpeaking =>
      direction == 'app_to_pstn' || direction == 'app_to_other';
}

/// Abstract local-only transcript repository.
/// Never syncs transcripts or audio to any cloud server.
abstract class TranscriptRepository {
  Future<void> upsertCallRecord(CallTranscriptRecord record);
  Future<void> saveFinalUtterance(TranscriptEntryRecord entry);
  Future<List<CallTranscriptRecord>> listCallRecords();
  Future<void> deleteCallRecord(String callId);
  Future<void> clearAll();
  Future<void> close();
}

/// Production SQLite implementation using `sqflite`.
class SqfliteTranscriptRepository implements TranscriptRepository {
  static const _dbName = 'talkbridge_transcripts.db';
  static const _dbVersion = 1;

  Database? _db;

  Future<Database> _getDb() async {
    if (_db != null && _db!.isOpen) return _db!;
    final dbPath = await getDatabasesPath();
    final path = p.join(dbPath, _dbName);
    _db = await openDatabase(
      path,
      version: _dbVersion,
      onConfigure: (db) async {
        await db.execute('PRAGMA foreign_keys = ON');
      },
      onCreate: (db, version) async {
        await db.execute('''
          CREATE TABLE call_transcripts (
            call_id TEXT PRIMARY KEY,
            counterpart_label TEXT NOT NULL,
            call_type TEXT NOT NULL,
            direction TEXT NOT NULL,
            my_language TEXT NOT NULL,
            other_language TEXT NOT NULL,
            started_at_ms INTEGER NOT NULL,
            ended_at_ms INTEGER,
            duration_seconds INTEGER NOT NULL DEFAULT 0
          )
        ''');
        await db.execute('''
          CREATE TABLE transcript_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            utterance_id TEXT NOT NULL,
            call_id TEXT NOT NULL,
            direction TEXT NOT NULL,
            source_language TEXT NOT NULL,
            target_language TEXT NOT NULL,
            source_text TEXT NOT NULL,
            translated_text TEXT NOT NULL,
            created_at_ms INTEGER NOT NULL,
            UNIQUE(call_id, utterance_id),
            FOREIGN KEY (call_id) REFERENCES call_transcripts(call_id) ON DELETE CASCADE
          )
        ''');
      },
    );
    return _db!;
  }

  @override
  Future<void> upsertCallRecord(CallTranscriptRecord record) async {
    final db = await _getDb();
    await db.insert(
      'call_transcripts',
      {
        'call_id': record.callId,
        'counterpart_label': record.counterpartLabel,
        'call_type': record.callType,
        'direction': record.direction,
        'my_language': record.myLanguage,
        'other_language': record.otherLanguage,
        'started_at_ms': record.startedAt.millisecondsSinceEpoch,
        'ended_at_ms': record.endedAt?.millisecondsSinceEpoch,
        'duration_seconds': record.durationSeconds,
      },
      conflictAlgorithm: ConflictAlgorithm.replace,
    );
  }

  @override
  Future<void> saveFinalUtterance(TranscriptEntryRecord entry) async {
    final db = await _getDb();
    await db.insert(
      'transcript_entries',
      {
        'utterance_id': entry.utteranceId,
        'call_id': entry.callId,
        'direction': entry.direction,
        'source_language': entry.sourceLanguage,
        'target_language': entry.targetLanguage,
        'source_text': entry.sourceText,
        'translated_text': entry.translatedText,
        'created_at_ms': entry.createdAt.millisecondsSinceEpoch,
      },
      conflictAlgorithm: ConflictAlgorithm.replace,
    );
  }

  @override
  Future<List<CallTranscriptRecord>> listCallRecords() async {
    final db = await _getDb();
    final calls = await db.query(
      'call_transcripts',
      orderBy: 'started_at_ms DESC',
    );
    final entries = await db.query(
      'transcript_entries',
      orderBy: 'created_at_ms ASC, id ASC',
    );

    final byCall = <String, List<TranscriptEntryRecord>>{};
    for (final row in entries) {
      final cid = row['call_id'] as String;
      byCall.putIfAbsent(cid, () => []).add(
            TranscriptEntryRecord(
              utteranceId: row['utterance_id'] as String,
              callId: cid,
              direction: row['direction'] as String,
              sourceLanguage: row['source_language'] as String,
              targetLanguage: row['target_language'] as String,
              sourceText: row['source_text'] as String,
              translatedText: row['translated_text'] as String,
              createdAt: DateTime.fromMillisecondsSinceEpoch(
                row['created_at_ms'] as int,
              ),
            ),
          );
    }

    return calls.map((row) {
      final cid = row['call_id'] as String;
      final endedMs = row['ended_at_ms'] as int?;
      return CallTranscriptRecord(
        callId: cid,
        counterpartLabel: row['counterpart_label'] as String,
        callType: row['call_type'] as String,
        direction: row['direction'] as String,
        myLanguage: row['my_language'] as String,
        otherLanguage: row['other_language'] as String,
        startedAt: DateTime.fromMillisecondsSinceEpoch(
          row['started_at_ms'] as int,
        ),
        endedAt: endedMs != null
            ? DateTime.fromMillisecondsSinceEpoch(endedMs)
            : null,
        durationSeconds: row['duration_seconds'] as int? ?? 0,
        entries: byCall[cid] ?? const [],
      );
    }).toList();
  }

  @override
  Future<void> deleteCallRecord(String callId) async {
    final db = await _getDb();
    await db.delete(
      'call_transcripts',
      where: 'call_id = ?',
      whereArgs: [callId],
    );
  }

  @override
  Future<void> clearAll() async {
    final db = await _getDb();
    await db.delete('transcript_entries');
    await db.delete('call_transcripts');
  }

  @override
  Future<void> close() async {
    if (_db != null && _db!.isOpen) {
      await _db!.close();
      _db = null;
    }
  }
}

/// Deterministic in-memory repository for unit and widget testing.
class InMemoryTranscriptRepository implements TranscriptRepository {
  final Map<String, CallTranscriptRecord> _calls = {};
  final Map<String, List<TranscriptEntryRecord>> _entries = {};
  final _changeController = StreamController<void>.broadcast();

  Stream<void> get onChanged => _changeController.stream;

  @override
  Future<void> upsertCallRecord(CallTranscriptRecord record) async {
    final existing = _calls[record.callId];
    _calls[record.callId] = CallTranscriptRecord(
      callId: record.callId,
      counterpartLabel: record.counterpartLabel,
      callType: record.callType,
      direction: record.direction,
      myLanguage: record.myLanguage,
      otherLanguage: record.otherLanguage,
      startedAt: existing?.startedAt ?? record.startedAt,
      endedAt: record.endedAt ?? existing?.endedAt,
      durationSeconds: record.durationSeconds > 0
          ? record.durationSeconds
          : (existing?.durationSeconds ?? 0),
    );
    _changeController.add(null);
  }

  @override
  Future<void> saveFinalUtterance(TranscriptEntryRecord entry) async {
    final list = _entries.putIfAbsent(entry.callId, () => []);
    final idx = list.indexWhere((e) => e.utteranceId == entry.utteranceId);
    if (idx >= 0) {
      list[idx] = entry;
    } else {
      list.add(entry);
    }
    _changeController.add(null);
  }

  @override
  Future<List<CallTranscriptRecord>> listCallRecords() async {
    final result = _calls.values.map((c) {
      return c.copyWith(entries: List.unmodifiable(_entries[c.callId] ?? []));
    }).toList();
    result.sort((a, b) => b.startedAt.compareTo(a.startedAt));
    return result;
  }

  @override
  Future<void> deleteCallRecord(String callId) async {
    _calls.remove(callId);
    _entries.remove(callId);
    _changeController.add(null);
  }

  @override
  Future<void> clearAll() async {
    _calls.clear();
    _entries.clear();
    _changeController.add(null);
  }

  @override
  Future<void> close() async {
    await _changeController.close();
  }
}
