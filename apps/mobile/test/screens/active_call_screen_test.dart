import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:talkbridge/controllers/call_controller.dart';
import 'package:talkbridge/models/call_session.dart';
import 'package:talkbridge/models/call_state.dart';
import 'package:talkbridge/screens/call/active_call_screen.dart';

void main() {
  Widget buildTestScreen(CallController controller, {VoidCallback? onReturnHome}) {
    return MaterialApp(
      home: ActiveCallScreen(
        controller: controller,
        onReturnHome: onReturnHome,
      ),
    );
  }

  group('ActiveCallScreen Widget Tests (Hour 15)', () {
    testWidgets('1. Renders ringing status and counterpart number correctly',
        (WidgetTester tester) async {
      final session = CallSession(
        direction: CallDirection.outgoing,
        counterpartNumber: '+91 98765 43210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
        status: CallStatus.ringing,
      );
      final controller = CallController(initialSession: session);

      await tester.pumpWidget(buildTestScreen(controller));
      await tester.pump();

      expect(find.text('+91 98765 43210'), findsOneWidget);
      expect(find.text('Ringing...'), findsWidgets);
      expect(find.text('Outgoing Call'), findsOneWidget);
      expect(find.text('End Call'), findsOneWidget);
    });

    testWidgets('2. Tamil/Telugu pair displays correctly with native scripts',
        (WidgetTester tester) async {
      final session = CallSession(
        direction: CallDirection.outgoing,
        counterpartNumber: '+91 98765 43210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
        status: CallStatus.connectedPassthrough,
      );
      final controller = CallController(initialSession: session);

      await tester.pumpWidget(buildTestScreen(controller));
      await tester.pump();

      expect(find.textContaining('தமிழ் (Tamil)'), findsOneWidget);
      expect(find.textContaining('తెలుగు (Telugu)'), findsOneWidget);
      expect(find.text('You Speak'), findsOneWidget);
      expect(find.text('Counterpart Hears'), findsOneWidget);
    });

    testWidgets('3. Translation indicator reflects confirmed translated state',
        (WidgetTester tester) async {
      final session = CallSession(
        direction: CallDirection.outgoing,
        counterpartNumber: '+91 98765 43210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
        status: CallStatus.connectedTranslated,
        translationMode: TranslationMode.translating,
      );
      final controller = CallController(initialSession: session);

      await tester.pumpWidget(buildTestScreen(controller));
      await tester.pump();

      expect(find.text('Connected (Translation Active)'), findsWidgets);
      expect(find.text('Pause Translation (Normal Audio)'), findsOneWidget);
      expect(find.textContaining('AI translation active'), findsOneWidget);
    });

    testWidgets('4. Pending translation activation is NOT shown as active',
        (WidgetTester tester) async {
      final session = CallSession(
        direction: CallDirection.outgoing,
        counterpartNumber: '+91 98765 43210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
        status: CallStatus.connectedPassthrough,
        translationMode: TranslationMode.activating,
        isPendingOperation: true,
      );
      final controller = CallController(initialSession: session);

      await tester.pumpWidget(buildTestScreen(controller));
      await tester.pump();

      // Should show pending text, not active translated text!
      expect(find.text('Switching language bridge...'), findsOneWidget);
      expect(find.text('Pause Translation (Normal Audio)'), findsNothing);
      expect(find.byType(CircularProgressIndicator), findsOneWidget);
    });

    testWidgets('5. Mute and speaker controls do not falsely claim operational status and show pending notice',
        (WidgetTester tester) async {
      final session = CallSession(
        direction: CallDirection.outgoing,
        counterpartNumber: '+91 98765 43210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
        status: CallStatus.connectedPassthrough,
      );
      final controller = CallController(initialSession: session);

      await tester.pumpWidget(buildTestScreen(controller));
      await tester.pump();

      // Check buttons are labeled with pending indicator
      expect(find.text('Mute (Pending)'), findsOneWidget);
      expect(find.text('Speaker (Pending)'), findsOneWidget);

      // Tapping mute displays the honest disclosure snackbar
      await tester.tap(find.byIcon(Icons.mic_off_outlined));
      await tester.pumpAndSettle();

      expect(find.textContaining('Microphone mute control pending Phase 3'), findsOneWidget);
    });

    testWidgets('6. Ended state displays correctly with Return to Call Home button',
        (WidgetTester tester) async {
      bool returnedHome = false;
      final session = CallSession(
        direction: CallDirection.outgoing,
        counterpartNumber: '+91 98765 43210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
        status: CallStatus.ended,
        terminationReason: 'Call disconnected by counterpart',
      );
      final controller = CallController(initialSession: session);

      await tester.pumpWidget(buildTestScreen(
        controller,
        onReturnHome: () => returnedHome = true,
      ));
      await tester.pumpAndSettle();

      expect(find.text('Call Ended'), findsWidgets);
      expect(find.text('Return to Call Home'), findsOneWidget);
      expect(find.text('End Call'), findsNothing);

      await tester.tap(find.text('Return to Call Home'));
      await tester.pumpAndSettle();

      expect(returnedHome, isTrue);
    });

    testWidgets('7. Failed state displays clear, understandable error message',
        (WidgetTester tester) async {
      final session = CallSession(
        direction: CallDirection.outgoing,
        counterpartNumber: '+91 98765 43210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
        status: CallStatus.failed,
        errorMessage: 'SIP trunk connection refused by carrier.',
      );
      final controller = CallController(initialSession: session);

      await tester.pumpWidget(buildTestScreen(controller));
      await tester.pump();

      expect(find.text('Call Failed'), findsWidgets);
      expect(find.text('SIP trunk connection refused by carrier.'), findsOneWidget);
      expect(find.text('Return to Call Home'), findsOneWidget);
    });

    testWidgets('8. Small screen layout renders without overflow',
        (WidgetTester tester) async {
      tester.view.physicalSize = const Size(320, 480); // Small Android screen
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() {
        tester.view.resetPhysicalSize();
        tester.view.resetDevicePixelRatio();
      });

      final session = CallSession(
        direction: CallDirection.outgoing,
        counterpartNumber: '+91 98765 43210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
        status: CallStatus.connectedTranslated,
        translationMode: TranslationMode.translating,
      );
      final controller = CallController(initialSession: session);

      await tester.pumpWidget(buildTestScreen(controller));
      await tester.pump();

      // No overflow exceptions
      expect(tester.takeException(), isNull);
      expect(find.byType(ActiveCallScreen), findsOneWidget);
    });
  });
}
