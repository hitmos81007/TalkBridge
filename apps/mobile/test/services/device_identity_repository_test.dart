import 'package:flutter_test/flutter_test.dart';
import 'package:talkbridge/models/device_identity.dart';
import 'package:talkbridge/services/device_identity_repository.dart';
import 'package:talkbridge/services/secure_credential_store.dart';

void main() {
  group('DeviceIdentityRepository Unit Tests (Hour 16 & Checkpoint A)', () {
    test('getOrCreateIdentity generates and stores new UUID on fresh launch', () async {
      final repo = FakeDeviceIdentityRepository();
      final identity = await repo.getOrCreateIdentity();

      expect(identity.installationId.length, equals(36));
      expect(identity.isRegistered, isFalse);

      // Verify second call retrieves the exact same identity
      final identity2 = await repo.getOrCreateIdentity();
      expect(identity2.installationId, equals(identity.installationId));
    });

    test('saveIdentity updates and persists registration details', () async {
      final repo = FakeDeviceIdentityRepository();
      final original = await repo.getOrCreateIdentity();

      final registered = original.copyWith(
        deviceId: 'backend-dev-uuid-1234',
        assignedDid: '+91 80 4736 9999',
        displayName: 'Pixel Test',
        deviceToken: 'tb_dev.eyJhbGciOiJIUzI1NiJ9.sig',
      );
      await repo.saveIdentity(registered);

      final loaded = await repo.getOrCreateIdentity();
      expect(loaded.isRegistered, isTrue);
      expect(loaded.deviceId, equals('backend-dev-uuid-1234'));
      expect(loaded.assignedDid, equals('+91 80 4736 9999'));
      expect(loaded.displayName, equals('Pixel Test'));
      expect(loaded.deviceToken, equals('tb_dev.eyJhbGciOiJIUzI1NiJ9.sig'));
    });

    test('Initializes with provided initial identity', () async {
      final custom = DeviceIdentity.initial('custom-uuid-1234-5678');
      final repo = FakeDeviceIdentityRepository(initialIdentity: custom);
      final identity = await repo.getOrCreateIdentity();

      expect(identity.installationId, equals('custom-uuid-1234-5678'));
    });

    test('clearIdentity resets in-memory repository to null', () async {
      final repo = FakeDeviceIdentityRepository();
      final id1 = await repo.getOrCreateIdentity();
      expect(id1.installationId.length, equals(36));

      await repo.clearIdentity();
      final id2 = await repo.getOrCreateIdentity();
      // Generates a new random identity after clear
      expect(id2.installationId.length, equals(36));
    });

    test('LocalDeviceIdentityRepository isolates deviceToken into SecureCredentialStore', () async {
      final secureStore = FakeSecureCredentialStore();
      final repo = LocalDeviceIdentityRepository(secureStore: secureStore);

      final initial = await repo.getOrCreateIdentity();
      expect(initial.deviceToken, isNull);

      final registered = initial.copyWith(
        deviceId: 'device-id-999',
        deviceToken: 'tb_dev.secure_token_abc.123',
      );
      await repo.saveIdentity(registered);

      // Token must be stored in secure store
      final secureToken = await secureStore.read(LocalDeviceIdentityRepository.deviceTokenSecretKey);
      expect(secureToken, equals('tb_dev.secure_token_abc.123'));

      // Loaded identity must have the token populated from secure store
      final loaded = await repo.getOrCreateIdentity();
      expect(loaded.deviceToken, equals('tb_dev.secure_token_abc.123'));

      // Clearing identity wipes the secure store as well
      await repo.clearIdentity();
      expect(await secureStore.read(LocalDeviceIdentityRepository.deviceTokenSecretKey), isNull);
    });
  });
}
