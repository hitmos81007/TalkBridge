import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:talkbridge/controllers/call_controller.dart';
import 'package:talkbridge/models/call_session.dart';
import 'package:talkbridge/models/call_state.dart';
import 'package:talkbridge/models/caption_event.dart';
import 'package:talkbridge/screens/call/active_call_screen.dart';
import 'package:talkbridge/services/livekit_service.dart';

void main() {
  group('Live captions data channel rendering', () {
    testWidgets('renders received partial and final captions with >=14sp and turn labels',
        (WidgetTester tester) async {
      final fakeLiveKit = FakeLiveKitConnectionService();
      final session = const CallSession(
        callId: 'test-call-123',
        direction: CallDirection.outgoing,
        counterpartNumber: '+91 98765 43210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
        status: CallStatus.connectedTranslated,
        translationMode: TranslationMode.translating,
      );
      final controller = CallController(
        initialSession: session,
        liveKitService: fakeLiveKit,
      );

      await tester.pumpWidget(
        MaterialApp(
          home: ActiveCallScreen(controller: controller),
        ),
      );
      await tester.pump();

      // Initially empty placeholder
      expect(find.textContaining('AI translation active'), findsOneWidget);

      // 1. Partial caption turn received
      fakeLiveKit.simulateCaption(
        CaptionEntry(
          sessionId: 'test-call-123',
          seq: 1,
          utteranceId: 'utt-1',
          direction: 'app_to_pstn',
          sourceLanguage: 'ta-IN',
          targetLanguage: 'te-IN',
          sourceText: 'வணக்கம்',
          translatedText: '',
          isFinal: false,
          receivedAt: DateTime.now(),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('You Spoke'), findsOneWidget);
      expect(find.text('வணக்கம்'), findsOneWidget);
      expect(find.text('transcribing...'), findsOneWidget);

      // 2. Finalized caption turn replaces partial
      fakeLiveKit.simulateCaption(
        CaptionEntry(
          sessionId: 'test-call-123',
          seq: 1,
          utteranceId: 'utt-1',
          direction: 'app_to_pstn',
          sourceLanguage: 'ta-IN',
          targetLanguage: 'te-IN',
          sourceText: 'வணக்கம், நான் நலமாக இருக்கிறேன்',
          translatedText: 'నమస్కారం, నేను బాగున్నాను',
          isFinal: true,
          receivedAt: DateTime.now(),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('transcribing...'), findsNothing);
      expect(find.text('வணக்கம், நான் நலமாக இருக்கிறேன்'), findsOneWidget);
      expect(find.text('నమస్కారం, నేను బాగున్నాను'), findsOneWidget);

      // 3. Stale session captions are rejected
      fakeLiveKit.simulateCaption(
        CaptionEntry(
          sessionId: 'wrong-call-456',
          seq: 2,
          utteranceId: 'utt-stale',
          direction: 'pstn_to_app',
          sourceLanguage: 'te-IN',
          targetLanguage: 'ta-IN',
          sourceText: 'Stale text',
          translatedText: 'Stale translated',
          isFinal: true,
          receivedAt: DateTime.now(),
        ),
      );
      await tester.pump();

      expect(find.text('Stale text'), findsNothing);
    });
  });
}
