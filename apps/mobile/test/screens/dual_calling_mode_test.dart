import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:talkbridge/app/talkbridge_app.dart';
import 'package:talkbridge/controllers/call_controller.dart';
import 'package:talkbridge/controllers/device_controller.dart';
import 'package:talkbridge/controllers/preferences_controller.dart';
import 'package:talkbridge/models/device_identity.dart';
import 'package:talkbridge/models/language_preferences.dart';
import 'package:talkbridge/screens/call/active_call_screen.dart';
import 'package:talkbridge/services/call_service.dart';
import 'package:talkbridge/services/device_identity_repository.dart';
import 'package:talkbridge/services/device_registration_service.dart';
import 'package:talkbridge/services/fake_preferences_repository.dart';
import 'package:talkbridge/services/livekit_service.dart';
import 'package:talkbridge/services/notification_service.dart';
import 'package:talkbridge/services/permission_service.dart';

void main() {
  group('Dual Calling Modes UI & Consent Gate Tests (Checkpoint 4 & 6)', () {
    late FakePermissionService fakePermissionService;
    late DeviceController registeredDeviceController;
    late PreferencesController prefsController;
    late FakeLiveKitConnectionService fakeLiveKit;
    late CallController callController;
    late FakeCallService fakeCallService;
    late FakeNotificationService fakeNotif;

    setUp(() async {
      fakePermissionService = FakePermissionService(
        microphoneStatus: AppPermissionStatus.granted,
        notificationStatus: AppPermissionStatus.granted,
      );
      final initialId = DeviceIdentity(
        installationId: '12345678-abcd-4ef0-9123-456789abcdef',
        deviceId: 'dev-caller-1',
        deviceToken: 'tb_dev.tok',
        inviteCode: 'TB-CALL-1234',
        displayName: 'Caller',
      );
      registeredDeviceController = DeviceController(
        repository: FakeDeviceIdentityRepository(initialIdentity: initialId),
        registrationService: FakeDeviceRegistrationService(),
        initialIdentity: initialId,
      );
      prefsController = PreferencesController(
        repository: FakePreferencesRepository(
          initialPreferences: const LanguagePreferences(
            myLanguage: 'ta-IN',
            otherLanguage: 'te-IN',
            onboardingCompleted: true,
          ),
        ),
      );
      await prefsController.load();

      fakeLiveKit = FakeLiveKitConnectionService();
      callController = CallController(
        liveKitService: fakeLiveKit,
        permissionService: fakePermissionService,
      );
      fakeCallService = FakeCallService(controller: callController);
      fakeNotif = FakeNotificationService();
    });

    tearDown(() async {
      callController.dispose();
      await fakeLiveKit.dispose();
      await fakeNotif.dispose();
    });

    testWidgets('Switch to Internet Call shows shareable code, initiates invite, and joins ActiveCallScreen',
        (WidgetTester tester) async {
      tester.view.physicalSize = const Size(800, 1400);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() {
        tester.view.resetPhysicalSize();
        tester.view.resetDevicePixelRatio();
      });

      await tester.pumpWidget(
        TalkBridgeApp(
          permissionService: fakePermissionService,
          preferencesController: prefsController,
          deviceController: registeredDeviceController,
          callController: callController,
          callService: fakeCallService,
          notificationService: fakeNotif,
          liveKitService: fakeLiveKit,
        ),
      );
      await tester.pumpAndSettle();

      // Switch to Internet Call mode
      await tester.tap(find.text('Internet Call'));
      await tester.pumpAndSettle();

      expect(find.text('MY SHAREABLE INVITE CODE'), findsOneWidget);
      expect(find.text('TB-CALL-1234'), findsOneWidget);

      // Enter friend invite code and tap Invite & Call
      await tester.enterText(find.byType(TextField), 'TB-PEER-9999');
      await tester.pumpAndSettle();
      await tester.tap(find.text('Invite & Call (Internet)'));
      await tester.pumpAndSettle();

      // Navigated to ActiveCallScreen with Internet Call transport pill & waiting state
      expect(find.byType(ActiveCallScreen), findsOneWidget);
      expect(find.text('Internet Call'), findsOneWidget);
      expect(find.textContaining('Peer (TB-PEER-9999)'), findsOneWidget);

      // Connect LiveKit -> moves to active connected passthrough
      callController.syncFromBackend(
        backendStatus: 'active',
        mode: 'passthrough',
        isWorkerReady: true,
        callerConsented: false,
        peerConsented: false,
      );
      await tester.pumpAndSettle();

      expect(find.text('Start Translation'), findsOneWidget);

      // Tapping Start Translation opens mandatory AI Consent dialog before enabling
      await tester.tap(find.text('Start Translation'));
      await tester.pumpAndSettle();
      expect(find.text('AI Translation Consent'), findsOneWidget);

      await tester.tap(find.text('Confirm & Start'));
      await tester.pumpAndSettle();
      expect(callController.isTranslated, isTrue);
      expect(find.text('Pause Translation (Normal Audio)'), findsOneWidget);

      // End Call cleans up timers and LiveKit disconnect cleanly
      await tester.tap(find.text('End Call'));
      await tester.pumpAndSettle();
      expect(callController.isEnded, isTrue);
    });
  });
}
