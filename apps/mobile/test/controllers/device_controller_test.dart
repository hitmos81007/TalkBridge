import 'package:flutter_test/flutter_test.dart';
import 'package:talkbridge/controllers/device_controller.dart';
import 'package:talkbridge/services/device_identity_repository.dart';
import 'package:talkbridge/services/device_registration_service.dart';

void main() {
  group('DeviceController Unit Tests (Hour 16)', () {
    test('1. Initial state is un-initialized until initialize() is called', () async {
      final repo = FakeDeviceIdentityRepository();
      final service = FakeDeviceRegistrationService();
      final controller = DeviceController(repository: repo, registrationService: service);

      expect(controller.identity, isNull);
      expect(controller.isRegistered, isFalse);
      expect(controller.isLoading, isFalse);

      await controller.initialize();

      expect(controller.identity, isNotNull);
      expect(controller.identity!.installationId.length, equals(36));
      expect(controller.isRegistered, isFalse);
    });

    test('2. registerDevice success updates identity and sets success message', () async {
      final repo = FakeDeviceIdentityRepository();
      final service = FakeDeviceRegistrationService(shouldSucceed: true);
      final controller = DeviceController(repository: repo, registrationService: service);

      await controller.initialize();
      final success = await controller.registerDevice(displayName: 'Test Phone');

      expect(success, isTrue);
      expect(controller.isRegistered, isTrue);
      expect(controller.identity!.deviceId, isNotNull);
      expect(controller.identity!.displayName, equals('Test Phone'));
      expect(controller.successMessage, contains('registered successfully'));
      expect(controller.errorMessage, isNull);
    });

    test('3. registerDevice failure sets errorMessage and retains existing identity', () async {
      final repo = FakeDeviceIdentityRepository();
      final service = FakeDeviceRegistrationService(
        shouldSucceed: false,
        failureMessage: 'Connection refused by backend',
      );
      final controller = DeviceController(repository: repo, registrationService: service);

      await controller.initialize();
      final originalId = controller.identity!.installationId;

      final success = await controller.registerDevice();

      expect(success, isFalse);
      expect(controller.isRegistered, isFalse);
      expect(controller.identity!.installationId, equals(originalId));
      expect(controller.errorMessage, equals('Connection refused by backend'));
      expect(controller.successMessage, isNull);
    });

    test('4. clearMessages resets active notices', () async {
      final repo = FakeDeviceIdentityRepository();
      final service = FakeDeviceRegistrationService(shouldSucceed: false);
      final controller = DeviceController(repository: repo, registrationService: service);

      await controller.initialize();
      await controller.registerDevice();
      expect(controller.errorMessage, isNotNull);

      controller.clearMessages();
      expect(controller.errorMessage, isNull);
      expect(controller.successMessage, isNull);
    });
  });
}
