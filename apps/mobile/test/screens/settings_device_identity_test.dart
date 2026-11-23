import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:talkbridge/controllers/device_controller.dart';
import 'package:talkbridge/controllers/preferences_controller.dart';
import 'package:talkbridge/models/device_identity.dart';
import 'package:talkbridge/screens/settings/settings_screen.dart';
import 'package:talkbridge/services/device_identity_repository.dart';
import 'package:talkbridge/services/device_registration_service.dart';
import 'package:talkbridge/services/fake_preferences_repository.dart';
import 'package:talkbridge/services/permission_service.dart';
import 'package:talkbridge/widgets/preferences_scope.dart';

void main() {
  Widget buildSettingsScreen({
    required DeviceController deviceController,
  }) {
    final prefsRepo = FakePreferencesRepository();
    final prefsController = PreferencesController(repository: prefsRepo);

    return MaterialApp(
      home: PreferencesScope(
        controller: prefsController,
        child: SettingsScreen(
          permissionService: FakePermissionService(),
          deviceController: deviceController,
        ),
      ),
    );
  }

  group('SettingsScreen Device Identity Widget Tests (Hour 16)', () {
    testWidgets('1. Renders DEVICE & NETWORK IDENTITY section with un-registered state',
        (WidgetTester tester) async {
      tester.view.physicalSize = const Size(800, 1400);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() {
        tester.view.resetPhysicalSize();
        tester.view.resetDevicePixelRatio();
      });

      final initial = DeviceIdentity.initial('12345678-abcd-4ef0-9123-456789abcdef');
      final repo = FakeDeviceIdentityRepository(initialIdentity: initial);
      final service = FakeDeviceRegistrationService();
      final controller = DeviceController(
        repository: repo,
        registrationService: service,
        initialIdentity: initial,
      );

      await tester.pumpWidget(buildSettingsScreen(deviceController: controller));
      await tester.pump();

      expect(find.text('DEVICE & NETWORK IDENTITY'), findsOneWidget);
      expect(find.text('App Installation ID'), findsOneWidget);
      expect(find.text('12345678-abcd-4ef0-9123-456789abcdef'), findsOneWidget);
      expect(find.text('Local Only (Unregistered)'), findsOneWidget);
      expect(find.text('Register with TalkBridge'), findsOneWidget);
    });

    testWidgets('2. Tapping Register with TalkBridge succeeds and displays Registered state',
        (WidgetTester tester) async {
      tester.view.physicalSize = const Size(800, 1400);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() {
        tester.view.resetPhysicalSize();
        tester.view.resetDevicePixelRatio();
      });

      final initial = DeviceIdentity.initial('12345678-abcd-4ef0-9123-456789abcdef');
      final repo = FakeDeviceIdentityRepository(initialIdentity: initial);
      final service = FakeDeviceRegistrationService(
        shouldSucceed: true,
        assignedDid: 'TalkBridge bridge number — pending allocation',
      );
      final controller = DeviceController(
        repository: repo,
        registrationService: service,
        initialIdentity: initial,
      );

      await tester.pumpWidget(buildSettingsScreen(deviceController: controller));
      await tester.pump();

      // Tap Register button
      await tester.tap(find.text('Register with TalkBridge'));
      await tester.pumpAndSettle();

      expect(find.text('Registered'), findsOneWidget);
      expect(find.text('Backend Device ID'), findsOneWidget);
      expect(find.text('Assigned Bridge DID'), findsOneWidget);
      expect(find.text('TalkBridge bridge number — pending allocation'), findsOneWidget);
      expect(find.text('Sync Device Profile'), findsOneWidget);
      expect(find.textContaining('Device registered successfully'), findsOneWidget);
    });

    testWidgets('3. Registration failure displays inline error banner with honest reason',
        (WidgetTester tester) async {
      tester.view.physicalSize = const Size(800, 1400);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() {
        tester.view.resetPhysicalSize();
        tester.view.resetDevicePixelRatio();
      });

      final initial = DeviceIdentity.initial('12345678-abcd-4ef0-9123-456789abcdef');
      final repo = FakeDeviceIdentityRepository(initialIdentity: initial);
      final service = FakeDeviceRegistrationService(
        shouldSucceed: false,
        failureMessage: 'TalkBridge control plane unreachable. Check network.',
      );
      final controller = DeviceController(
        repository: repo,
        registrationService: service,
        initialIdentity: initial,
      );

      await tester.pumpWidget(buildSettingsScreen(deviceController: controller));
      await tester.pump();

      await tester.tap(find.text('Register with TalkBridge'));
      await tester.pumpAndSettle();

      expect(find.text('Local Only (Unregistered)'), findsOneWidget);
      expect(find.text('TalkBridge control plane unreachable. Check network.'), findsOneWidget);
      expect(find.text('Register with TalkBridge'), findsOneWidget);
    });
  });
}
