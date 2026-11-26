import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:talkbridge/app/app_theme.dart';
import 'package:talkbridge/controllers/call_controller.dart';
import 'package:talkbridge/db/transcript_database.dart';
import 'package:talkbridge/models/caption_event.dart';
import 'package:talkbridge/models/language_preferences.dart';
import 'package:talkbridge/screens/call/active_call_screen.dart';
import 'package:talkbridge/screens/history/history_screen.dart';
import 'package:talkbridge/services/livekit_service.dart';
import 'package:talkbridge/services/permission_service.dart';

void main() {
  group('Local transcript persistence & HistoryScreen', () {
    test('CallController persists only finalized captions and call summary', () async {
      final repo = InMemoryTranscriptRepository();
      final liveKit = FakeLiveKitConnectionService();
      final controller = CallController(
        liveKitService: liveKit,
        transcriptRepository: repo,
      );

      controller.startOutgoingCall(
        destinationE164: '+919876543210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
        callId: 'call-persist-1',
      );
      controller.onPstnAnswered(callId: 'call-persist-1');

      // Partial caption should NOT be persisted to SQLite/repository
      liveKit.simulateCaption(
        CaptionEntry(
          sessionId: 'call-persist-1',
          seq: 1,
          utteranceId: 'u1',
          direction: 'app_to_pstn',
          sourceLanguage: 'ta-IN',
          targetLanguage: 'te-IN',
          sourceText: 'வண...',
          translatedText: 'నమ...',
          isFinal: false,
          receivedAt: DateTime.now(),
        ),
      );
      await Future<void>.delayed(const Duration(milliseconds: 20));
      var records = await repo.listCallRecords();
      expect(records, isEmpty);

      // Final caption SHOULD be persisted
      liveKit.simulateCaption(
        CaptionEntry(
          sessionId: 'call-persist-1',
          seq: 2,
          utteranceId: 'u1',
          direction: 'app_to_pstn',
          sourceLanguage: 'ta-IN',
          targetLanguage: 'te-IN',
          sourceText: 'வணக்கம்',
          translatedText: 'నమస్కారం',
          isFinal: true,
          receivedAt: DateTime.now(),
        ),
      );
      await Future<void>.delayed(const Duration(milliseconds: 20));
      controller.onCallEnded(reason: 'Completed');
      await Future<void>.delayed(const Duration(milliseconds: 30));

      records = await repo.listCallRecords();
      expect(records, hasLength(1));
      expect(records.first.callId, 'call-persist-1');
      expect(records.first.entries, hasLength(1));
      expect(records.first.entries.first.translatedText, 'నమస్కారం');

      await repo.deleteCallRecord('call-persist-1');
      expect(await repo.listCallRecords(), isEmpty);
      controller.dispose();
    });

    testWidgets('HistoryScreen displays persisted calls and supports clearAll', (tester) async {
      final repo = InMemoryTranscriptRepository();
      await repo.upsertCallRecord(
        CallTranscriptRecord(
          callId: 'call-hist-1',
          counterpartLabel: 'PeerFriend',
          callType: 'internet',
          direction: 'outgoing',
          myLanguage: 'ta-IN',
          otherLanguage: 'te-IN',
          startedAt: DateTime.now(),
          durationSeconds: 42,
        ),
      );
      await repo.saveFinalUtterance(
        TranscriptEntryRecord(
          utteranceId: 'u1',
          callId: 'call-hist-1',
          direction: 'app_to_other',
          sourceLanguage: 'ta-IN',
          targetLanguage: 'te-IN',
          sourceText: 'எப்படி இருக்கீங்க?',
          translatedText: 'మీరు ఎలా ఉన్నారు?',
          createdAt: DateTime.now(),
        ),
      );

      await tester.pumpWidget(
        MaterialApp(
          theme: AppTheme.darkTheme,
          home: HistoryScreen(transcriptRepository: repo),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('PeerFriend'), findsOneWidget);
      expect(find.textContaining('1 lines'), findsOneWidget);

      await tester.tap(find.text('PeerFriend'));
      await tester.pumpAndSettle();
      expect(find.text('మీరు ఎలా ఉన్నారు?'), findsOneWidget);

      await tester.tap(find.byIcon(Icons.delete_sweep_outlined));
      await tester.pumpAndSettle();
      expect(find.text('No conversations yet'), findsOneWidget);
    });
  });

  group('Location permission & Share Location', () {
    testWidgets('Share Location requests permission and handles denied state', (tester) async {
      final perms = FakePermissionService(
        microphoneStatus: AppPermissionStatus.granted,
        locationStatus: AppPermissionStatus.denied,
      );
      final liveKit = FakeLiveKitConnectionService();
      final controller = CallController(
        liveKitService: liveKit,
        permissionService: perms,
      );
      controller.startOutgoingCall(
        destinationE164: '+919876543210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
        callId: 'call-loc-1',
      );
      controller.onPstnAnswered(callId: 'call-loc-1');

      await tester.pumpWidget(
        MaterialApp(
          theme: AppTheme.darkTheme,
          home: ActiveCallScreen(controller: controller),
        ),
      );
      await tester.pump();

      expect(find.text('Location'), findsOneWidget);
      await tester.tap(find.text('Location'));
      await tester.pumpAndSettle();

      expect(perms.locationRequestCount, 1);
      expect(find.textContaining('Location permission is required'), findsOneWidget);
      controller.dispose();
    });

    testWidgets('CallController tracks reconnecting state in ActiveCallScreen', (tester) async {
      final liveKit = FakeLiveKitConnectionService();
      final controller = CallController(liveKitService: liveKit);
      controller.startOutgoingCall(
        destinationE164: '+919876543210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
        callId: 'call-reconn-1',
      );
      controller.onPstnAnswered(callId: 'call-reconn-1');

      await tester.pumpWidget(
        MaterialApp(
          theme: AppTheme.darkTheme,
          home: ActiveCallScreen(controller: controller),
        ),
      );

      controller.onWebRtcReconnecting();
      await tester.pump();
      expect(find.text('Reconnecting audio...'), findsOneWidget);

      controller.onWebRtcConnected();
      await tester.pump();
      expect(find.text('Reconnecting audio...'), findsNothing);
      controller.dispose();
    });

    test('CP8 Privacy: saveLocalTranscripts defaults to false, round-trips opt-in, and blocks persistence when off', () async {
      const defaults = LanguagePreferences();
      expect(defaults.saveLocalTranscripts, isFalse);

      final optedIn = defaults.copyWith(saveLocalTranscripts: true);
      final restored = LanguagePreferences.fromJson(optedIn.toJson());
      expect(restored.saveLocalTranscripts, isTrue);

      final repo = InMemoryTranscriptRepository();
      final liveKit = FakeLiveKitConnectionService();
      final controller = CallController(
        liveKitService: liveKit,
        transcriptRepository: repo,
        shouldPersistTranscripts: () => false,
      );
      controller.startOutgoingCall(
        destinationE164: '+919876543210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
        callId: 'call-privacy-off',
      );
      liveKit.simulateCaption(
        CaptionEntry(
          sessionId: 'call-privacy-off',
          seq: 1,
          utteranceId: 'u-priv-1',
          direction: 'app_to_pstn',
          sourceLanguage: 'ta-IN',
          targetLanguage: 'te-IN',
          sourceText: 'வணக்கம்',
          translatedText: 'నమస్కారం',
          isFinal: true,
          receivedAt: DateTime.now(),
        ),
      );
      await Future<void>.delayed(const Duration(milliseconds: 20));
      final calls = await repo.listCallRecords();
      expect(calls, isEmpty);
      controller.dispose();
    });
  });
}
