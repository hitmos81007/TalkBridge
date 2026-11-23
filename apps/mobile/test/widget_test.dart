import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:talkbridge/app/talkbridge_app.dart';
import 'package:talkbridge/controllers/preferences_controller.dart';
import 'package:talkbridge/models/language_preferences.dart';
import 'package:talkbridge/screens/onboarding/welcome_screen.dart';
import 'package:talkbridge/services/fake_preferences_repository.dart';
import 'package:talkbridge/services/permission_service.dart';

void main() {
  group('TalkBridge Onboarding & App Shell Navigation Tests (Hour 13)', () {
    late FakePermissionService fakePermissionService;

    setUp(() {
      fakePermissionService = FakePermissionService(
        microphoneStatus: AppPermissionStatus.denied,
        notificationStatus: AppPermissionStatus.granted,
      );
    });

    testWidgets('First launch: shows Welcome/Onboarding screen with language selection',
        (WidgetTester tester) async {
      final fakeRepo = FakePreferencesRepository(
        initialPreferences: const LanguagePreferences(
          myLanguage: 'ta-IN',
          otherLanguage: 'te-IN',
          onboardingCompleted: false,
        ),
      );
      final controller = PreferencesController(repository: fakeRepo);
      await controller.load();

      await tester.pumpWidget(
        TalkBridgeApp(
          permissionService: fakePermissionService,
          preferencesController: controller,
        ),
      );
      await tester.pumpAndSettle();

      // Verify Welcome Screen is displayed
      expect(find.byType(WelcomeScreen), findsOneWidget);
      expect(find.text('Welcome to TalkBridge'), findsOneWidget);
      expect(find.textContaining('Speak your language'), findsOneWidget);
      expect(find.text('CONFIGURE YOUR CALL LANGUAGES'), findsOneWidget);
      expect(find.text('Get Started'), findsOneWidget);

      // Verify language options
      expect(find.text('தமிழ்'), findsWidgets);
      expect(find.text('తెలుగు'), findsWidgets);
      expect(find.text('Swap Languages'), findsOneWidget);

      // Verify navigation bar is NOT visible during onboarding
      expect(find.byType(NavigationBar), findsNothing);
    });

    testWidgets('First launch: swapping languages and tapping Get Started completes onboarding',
        (WidgetTester tester) async {
      final fakeRepo = FakePreferencesRepository(
        initialPreferences: const LanguagePreferences(
          myLanguage: 'ta-IN',
          otherLanguage: 'te-IN',
          onboardingCompleted: false,
        ),
      );
      final controller = PreferencesController(repository: fakeRepo);
      await controller.load();

      await tester.pumpWidget(
        TalkBridgeApp(
          permissionService: fakePermissionService,
          preferencesController: controller,
        ),
      );
      await tester.pumpAndSettle();

      // Tap Swap Languages
      await tester.tap(find.text('Swap Languages'));
      await tester.pumpAndSettle();

      // Scroll to Get Started button and tap
      await tester.ensureVisible(find.text('Get Started'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Get Started'));
      await tester.pumpAndSettle();

      // Should now be on CallHomeScreen with swapped languages
      expect(find.byType(WelcomeScreen), findsNothing);
      expect(find.byType(NavigationBar), findsOneWidget);
      expect(find.text('Call with Translation'), findsOneWidget);

      // Verify controller and repository state
      expect(controller.onboardingCompleted, isTrue);
      expect(controller.myLanguage, 'te-IN');
      expect(controller.otherLanguage, 'ta-IN');

      final saved = await fakeRepo.loadPreferences();
      expect(saved.onboardingCompleted, isTrue);
      expect(saved.myLanguage, 'te-IN');
      expect(saved.otherLanguage, 'ta-IN');
    });

    testWidgets('Subsequent launch: bypasses onboarding directly to Call Home screen',
        (WidgetTester tester) async {
      final fakeRepo = FakePreferencesRepository(
        initialPreferences: const LanguagePreferences(
          myLanguage: 'ta-IN',
          otherLanguage: 'te-IN',
          onboardingCompleted: true, // Already completed
        ),
      );
      final controller = PreferencesController(repository: fakeRepo);
      await controller.load();

      await tester.pumpWidget(
        TalkBridgeApp(
          permissionService: fakePermissionService,
          preferencesController: controller,
        ),
      );
      await tester.pumpAndSettle();

      // Onboarding bypassed
      expect(find.byType(WelcomeScreen), findsNothing);
      expect(find.text('Call with Translation'), findsOneWidget);
      expect(find.text('தமிழ் (Tamil)'), findsOneWidget);
      expect(find.text('తెలుగు (Telugu)'), findsOneWidget);

      // Bottom navigation tabs are available
      expect(find.text('Call'), findsOneWidget);
      expect(find.text('History'), findsOneWidget);
      expect(find.text('Settings'), findsOneWidget);
    });

    testWidgets('Dynamic synchronization: swapping languages on Call screen updates Settings',
        (WidgetTester tester) async {
      final fakeRepo = FakePreferencesRepository(
        initialPreferences: const LanguagePreferences(
          myLanguage: 'ta-IN',
          otherLanguage: 'te-IN',
          onboardingCompleted: true,
        ),
      );
      final controller = PreferencesController(repository: fakeRepo);
      await controller.load();

      await tester.pumpWidget(
        TalkBridgeApp(
          permissionService: fakePermissionService,
          preferencesController: controller,
        ),
      );
      await tester.pumpAndSettle();

      // Call screen initial state
      expect(find.text('தமிழ் (Tamil)'), findsOneWidget);
      expect(find.text('తెలుగు (Telugu)'), findsOneWidget);

      // Tap swap icon on Call screen
      await tester.tap(find.byTooltip('Swap languages'));
      await tester.pumpAndSettle();

      // Controller updated
      expect(controller.myLanguage, 'te-IN');
      expect(controller.otherLanguage, 'ta-IN');

      // Navigate to Settings
      await tester.tap(find.text('Settings'));
      await tester.pumpAndSettle();

      // Settings screen reflects swapped state
      expect(find.text('LANGUAGE PREFERENCES'), findsOneWidget);
      expect(find.text('DEVICE PERMISSIONS'), findsOneWidget);

      // Now tap Swap Languages in Settings
      await tester.tap(find.widgetWithText(OutlinedButton, 'Swap Languages'));
      await tester.pumpAndSettle();

      // Swapped back
      expect(controller.myLanguage, 'ta-IN');
      expect(controller.otherLanguage, 'te-IN');

      // Navigate back to Call tab
      await tester.tap(find.text('Call'));
      await tester.pumpAndSettle();

      // Call screen dynamically reflects the update
      expect(find.text('தமிழ் (Tamil)'), findsOneWidget);
      expect(find.text('తెలుగు (Telugu)'), findsOneWidget);
    });

    testWidgets('Corrupted storage fallback: recovers gracefully to default languages',
        (WidgetTester tester) async {
      final fakeRepo = FakePreferencesRepository(
        rawCorruptedData: '{corrupted_data_not_json',
      );
      final controller = PreferencesController(repository: fakeRepo);
      await controller.load();

      await tester.pumpWidget(
        TalkBridgeApp(
          permissionService: fakePermissionService,
          preferencesController: controller,
        ),
      );
      await tester.pumpAndSettle();

      // Falls back to safe initial state (onboardingCompleted = false)
      expect(find.byType(WelcomeScreen), findsOneWidget);
      expect(controller.myLanguage, 'ta-IN');
      expect(controller.otherLanguage, 'te-IN');
    });

    testWidgets('Storage error with Retry button recovers on retry',
        (WidgetTester tester) async {
      final fakeRepo = FakePreferencesRepository(shouldFailLoad: true);
      final controller = PreferencesController(repository: fakeRepo);
      await controller.load();

      await tester.pumpWidget(
        TalkBridgeApp(
          permissionService: fakePermissionService,
          preferencesController: controller,
        ),
      );
      await tester.pumpAndSettle();

      // Shows error message and Retry button
      expect(find.text('Retry'), findsOneWidget);
      expect(find.textContaining('Could not load preferences'), findsOneWidget);

      // Fix failure condition and tap retry
      fakeRepo.shouldFailLoad = false;
      await tester.tap(find.text('Retry'));
      await tester.pumpAndSettle();

      // Successfully transitions to WelcomeScreen
      expect(find.byType(WelcomeScreen), findsOneWidget);
    });

    testWidgets('Telephony boundary safeguard: does not initiate fake call',
        (WidgetTester tester) async {
      final fakeRepo = FakePreferencesRepository(
        initialPreferences: const LanguagePreferences(
          myLanguage: 'ta-IN',
          otherLanguage: 'te-IN',
          onboardingCompleted: true,
        ),
      );
      final controller = PreferencesController(repository: fakeRepo);
      await controller.load();

      await tester.pumpWidget(
        TalkBridgeApp(
          permissionService: fakePermissionService,
          preferencesController: controller,
        ),
      );
      await tester.pumpAndSettle();

      // Tap Call with Translation
      await tester.tap(find.text('Call with Translation'));
      await tester.pumpAndSettle();

      // Verify dialog appears stating telephony is not configured yet
      expect(find.text('Telephony Not Configured'), findsOneWidget);
      expect(find.textContaining('does not simulate fake telephone calls'), findsOneWidget);

      // Dismiss dialog
      await tester.tap(find.text('Understood'));
      await tester.pumpAndSettle();

      expect(find.text('Telephony Not Configured'), findsNothing);
    });

    testWidgets('History screen shows honest empty state',
        (WidgetTester tester) async {
      final fakeRepo = FakePreferencesRepository(
        initialPreferences: const LanguagePreferences(
          myLanguage: 'ta-IN',
          otherLanguage: 'te-IN',
          onboardingCompleted: true,
        ),
      );
      final controller = PreferencesController(repository: fakeRepo);
      await controller.load();

      await tester.pumpWidget(
        TalkBridgeApp(
          permissionService: fakePermissionService,
          preferencesController: controller,
        ),
      );
      await tester.pumpAndSettle();

      // Tap on History tab
      await tester.tap(find.text('History'));
      await tester.pumpAndSettle();

      // Verify History screen title and empty state headline
      expect(find.text('Call History'), findsOneWidget);
      expect(find.text('No conversations yet'), findsOneWidget);
      expect(find.textContaining('Completed TalkBridge calls'), findsOneWidget);
    });
  });
}
