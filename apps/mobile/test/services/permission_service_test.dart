import 'package:flutter_test/flutter_test.dart';
import 'package:talkbridge/services/permission_service.dart';

void main() {
  group('PermissionService Unit Tests (Hour 8)', () {
    late FakePermissionService permissionService;

    setUp(() {
      permissionService = FakePermissionService();
    });

    test('Initial check does not trigger request dialog', () async {
      final micStatus = await permissionService.checkMicrophonePermission();
      final notifStatus = await permissionService.checkNotificationPermission();

      expect(micStatus, AppPermissionStatus.denied);
      expect(notifStatus, AppPermissionStatus.denied);
      expect(permissionService.microphoneRequestCount, 0);
      expect(permissionService.notificationRequestCount, 0);
    });

    test('Handle GRANTED state for microphone and notifications', () async {
      permissionService.microphoneStatus = AppPermissionStatus.granted;
      permissionService.notificationStatus = AppPermissionStatus.granted;

      final micStatus = await permissionService.requestMicrophonePermission();
      final notifStatus = await permissionService.requestNotificationPermission();

      expect(micStatus, AppPermissionStatus.granted);
      expect(notifStatus, AppPermissionStatus.granted);
      expect(permissionService.microphoneRequestCount, 1);
      expect(permissionService.notificationRequestCount, 1);
    });

    test('Handle DENIED state for microphone and notifications', () async {
      permissionService.microphoneStatus = AppPermissionStatus.denied;
      permissionService.notificationStatus = AppPermissionStatus.denied;

      final micStatus = await permissionService.requestMicrophonePermission();
      final notifStatus = await permissionService.requestNotificationPermission();

      expect(micStatus, AppPermissionStatus.denied);
      expect(notifStatus, AppPermissionStatus.denied);
    });

    test('Handle PERMANENTLY DENIED state requiring settings navigation', () async {
      permissionService.microphoneStatus = AppPermissionStatus.permanentlyDenied;
      permissionService.notificationStatus = AppPermissionStatus.permanentlyDenied;

      final micStatus = await permissionService.checkMicrophonePermission();
      final notifStatus = await permissionService.checkNotificationPermission();

      expect(micStatus, AppPermissionStatus.permanentlyDenied);
      expect(notifStatus, AppPermissionStatus.permanentlyDenied);

      final opened = await permissionService.openAppSettings();
      expect(opened, isTrue);
      expect(permissionService.appSettingsOpened, isTrue);
    });

    test('Handle RESTRICTED and UNSUPPORTED states gracefully', () async {
      permissionService.microphoneStatus = AppPermissionStatus.restricted;
      permissionService.notificationStatus = AppPermissionStatus.unsupported;

      final micStatus = await permissionService.checkMicrophonePermission();
      final notifStatus = await permissionService.checkNotificationPermission();

      expect(micStatus, AppPermissionStatus.restricted);
      expect(notifStatus, AppPermissionStatus.unsupported);
    });
  });
}
