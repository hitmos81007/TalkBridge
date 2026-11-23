import 'package:flutter_test/flutter_test.dart';
import 'package:talkbridge/models/device_identity.dart';
import 'package:talkbridge/services/device_registration_service.dart';

void main() {
  group('DeviceRegistrationService Unit Tests (Hour 16)', () {
    test('FakeDeviceRegistrationService succeeds and updates identity', () async {
      final service = FakeDeviceRegistrationService(
        shouldSucceed: true,
        assignedDid: 'TalkBridge bridge number — pending allocation',
      );

      final initial = DeviceIdentity.initial('inst-uuid-1234-5678');
      final result = await service.registerDevice(
        currentIdentity: initial,
        displayName: 'Test Phone',
      );

      expect(result.success, isTrue);
      expect(result.identity, isNotNull);
      expect(result.identity!.isRegistered, isTrue);
      expect(result.identity!.deviceId, equals('tb-dev-fake-1234-5678'));
      expect(result.identity!.assignedDid, equals('TalkBridge bridge number — pending allocation'));
      expect(result.identity!.displayName, equals('Test Phone'));
      expect(result.identity!.deviceToken, isNotNull);
      expect(result.errorMessage, isNull);
    });

    test('FakeDeviceRegistrationService reports failure message on network error', () async {
      final service = FakeDeviceRegistrationService(
        shouldSucceed: false,
        failureMessage: 'Backend server timeout (simulated)',
      );

      final initial = DeviceIdentity.initial('inst-uuid-fail');
      final result = await service.registerDevice(currentIdentity: initial);

      expect(result.success, isFalse);
      expect(result.identity, isNull);
      expect(result.errorMessage, equals('Backend server timeout (simulated)'));
    });
  });
}
