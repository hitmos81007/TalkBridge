import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:talkbridge/app/talkbridge_app.dart';
import 'package:talkbridge/controllers/device_controller.dart';
import 'package:talkbridge/controllers/preferences_controller.dart';
import 'package:talkbridge/models/language_preferences.dart';
import 'package:talkbridge/screens/onboarding/welcome_screen.dart';
import 'package:talkbridge/services/device_identity_repository.dart';
import 'package:talkbridge/services/device_registration_service.dart';
import 'package:talkbridge/services/fake_preferences_repository.dart';
import 'package:talkbridge/services/permission_service.dart';
import 'package:talkbridge/services/secure_credential_store.dart';
import 'package:talkbridge/widgets/dialpad.dart';

void main() {
  group('TalkBridge App Shell, Onboarding & Call Dialpad Tests (Hours 13-14)', () {
    late FakePermissionService fakePermissionService;
    late DeviceController fakeDeviceController;

    setUp(() {
      fakePermissionService = FakePermissionService(
        microphoneStatus: AppPermissionStatus.denied,
        notificationStatus: AppPermissionStatus.granted,
      );
      fakeDeviceController = DeviceController(
        repository: LocalDeviceIdentityRepository(
          secureStore: FakeSecureCredentialStore(),
        ),
        registrationService: FakeDeviceRegistrationService(),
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
          deviceController: fakeDeviceController,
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
          deviceController: fakeDeviceController,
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
          deviceController: fakeDeviceController,
        ),
      );
      await tester.pumpAndSettle();

      // Onboarding bypassed
      expect(find.byType(WelcomeScreen), findsNothing);
      expect(find.text('Call with Translation'), findsOneWidget);
      expect(find.textContaining('தமிழ் (Tamil)'), findsOneWidget);
      expect(find.textContaining('తెలుగు (Telugu)'), findsOneWidget);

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
          deviceController: fakeDeviceController,
        ),
      );
      await tester.pumpAndSettle();

      // Call screen initial state
      expect(find.textContaining('தமிழ் (Tamil)'), findsOneWidget);
      expect(find.textContaining('తెలుగు (Telugu)'), findsOneWidget);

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
      expect(find.textContaining('தமிழ் (Tamil)'), findsOneWidget);
      expect(find.textContaining('తెలుగు (Telugu)'), findsOneWidget);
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
          deviceController: fakeDeviceController,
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
          deviceController: fakeDeviceController,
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

    testWidgets('Phone input: Country code +91 and Caller ID notice are visible',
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
          deviceController: fakeDeviceController,
        ),
      );
      await tester.pumpAndSettle();

      // Check for +91 prefix indicator and Caller ID disclosure
      expect(find.textContaining('+91'), findsWidgets);
      expect(find.textContaining('Caller ID:'), findsOneWidget);
      expect(find.textContaining('pending allocation'), findsOneWidget);
    });

    testWidgets('Phone input: Entering invalid number displays inline validation error and blocks call',
        (WidgetTester tester) async {
      tester.view.physicalSize = const Size(800, 1200);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() {
        tester.view.resetPhysicalSize();
        tester.view.resetDevicePixelRatio();
      });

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
          deviceController: fakeDeviceController,
        ),
      );
      await tester.pumpAndSettle();

      // 1. Tap call with empty input
      await tester.ensureVisible(find.text('Call with Translation'));
      await tester.tap(find.text('Call with Translation'));
      await tester.pumpAndSettle();

      // Verify inline error is visible and dialog did NOT open
      expect(find.textContaining('Please enter a mobile phone number'), findsOneWidget);
      expect(find.text('Telephony Not Configured'), findsNothing);

      // 2. Enter too-short number
      await tester.enterText(find.byType(TextField), '98765');
      await tester.pumpAndSettle();
      await tester.ensureVisible(find.text('Call with Translation'));
      await tester.tap(find.text('Call with Translation'));
      await tester.pumpAndSettle();

      expect(find.textContaining('too short'), findsOneWidget);
      expect(find.text('Telephony Not Configured'), findsNothing);

      // 3. Enter invalid starting digit
      await tester.enterText(find.byType(TextField), '5876543210');
      await tester.pumpAndSettle();
      await tester.ensureVisible(find.text('Call with Translation'));
      await tester.tap(find.text('Call with Translation'));
      await tester.pumpAndSettle();

      expect(find.textContaining('must start with 6, 7, 8, or 9'), findsOneWidget);
      expect(find.text('Telephony Not Configured'), findsNothing);
    });

    testWidgets('Phone input: Entering valid number shows positive confirmation and opens honest dialog on call',
        (WidgetTester tester) async {
      tester.view.physicalSize = const Size(800, 1200);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() {
        tester.view.resetPhysicalSize();
        tester.view.resetDevicePixelRatio();
      });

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
          deviceController: fakeDeviceController,
        ),
      );
      await tester.pumpAndSettle();

      // Enter valid Indian mobile number
      await tester.enterText(find.byType(TextField), '9876543210');
      await tester.pumpAndSettle();

      // Positive validation feedback appears
      expect(find.textContaining('Valid number (+91 98765 43210)'), findsOneWidget);

      // Tap Call with Translation
      await tester.ensureVisible(find.text('Call with Translation'));
      await tester.tap(find.text('Call with Translation'));
      await tester.pumpAndSettle();

      // Verify dialog appears with validated destination
      expect(find.text('Telephony Not Configured'), findsOneWidget);
      expect(find.textContaining('Validated Destination:'), findsOneWidget);
      expect(find.textContaining('+91 98765 43210  (+919876543210)'), findsOneWidget);

      // Dismiss dialog
      await tester.tap(find.text('Understood'));
      await tester.pumpAndSettle();
      expect(find.text('Telephony Not Configured'), findsNothing);
    });

    testWidgets('Phone input: Pasting formatted number with +91 normalizes properly',
        (WidgetTester tester) async {
      tester.view.physicalSize = const Size(800, 1200);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() {
        tester.view.resetPhysicalSize();
        tester.view.resetDevicePixelRatio();
      });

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
          deviceController: fakeDeviceController,
        ),
      );
      await tester.pumpAndSettle();

      // Enter formatted pasted number
      await tester.enterText(find.byType(TextField), '+91 98765-43210');
      await tester.pumpAndSettle();

      // Positive validation feedback appears with normalized format
      expect(find.textContaining('Valid number (+91 98765 43210)'), findsOneWidget);

      // Tap clear icon to clear input
      await tester.tap(find.byTooltip('Clear'));
      await tester.pumpAndSettle();

      expect(find.textContaining('Valid number'), findsNothing);
    });

    testWidgets('Dialpad toggle: Tapping Dialpad expands buttons, digit presses and backspace modify text',
        (WidgetTester tester) async {
      tester.view.physicalSize = const Size(800, 1200);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() {
        tester.view.resetPhysicalSize();
        tester.view.resetDevicePixelRatio();
      });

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
          deviceController: fakeDeviceController,
        ),
      );
      await tester.pumpAndSettle();

      // Dialpad not initially visible
      expect(find.byType(Dialpad), findsNothing);

      // Tap toggle button
      await tester.tap(find.text('Dialpad'));
      await tester.pumpAndSettle();

      // Dialpad is now visible
      expect(find.byType(Dialpad), findsOneWidget);

      // Tap digits 9, 8, 7
      await tester.ensureVisible(find.widgetWithText(InkWell, '9'));
      await tester.tap(find.widgetWithText(InkWell, '9'));
      await tester.pumpAndSettle();

      await tester.ensureVisible(find.widgetWithText(InkWell, '8'));
      await tester.tap(find.widgetWithText(InkWell, '8'));
      await tester.pumpAndSettle();

      await tester.ensureVisible(find.widgetWithText(InkWell, '7'));
      await tester.tap(find.widgetWithText(InkWell, '7'));
      await tester.pumpAndSettle();

      // Check field value
      expect(find.text('987'), findsOneWidget);

      // Tap backspace
      await tester.ensureVisible(find.byTooltip('Backspace'));
      await tester.tap(find.byTooltip('Backspace'));
      await tester.pumpAndSettle();

      expect(find.text('98'), findsOneWidget);

      // Toggle back to hide dialpad
      await tester.ensureVisible(find.text('Keyboard'));
      await tester.tap(find.text('Keyboard'));
      await tester.pumpAndSettle();

      expect(find.byType(Dialpad), findsNothing);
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
          deviceController: fakeDeviceController,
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
