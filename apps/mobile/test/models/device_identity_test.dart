import 'package:flutter_test/flutter_test.dart';
import 'package:talkbridge/models/device_identity.dart';

void main() {
  group('DeviceIdentity Model Unit Tests (Hour 16)', () {
    test('Initial factory sets un-registered state correctly', () {
      final identity = DeviceIdentity.initial('test-install-uuid-1234');
      expect(identity.installationId, equals('test-install-uuid-1234'));
      expect(identity.deviceId, isNull);
      expect(identity.isRegistered, isFalse);
      expect(identity.statusLabel, equals('Local Only (Unregistered)'));
    });

    test('isRegistered reflects presence of backend deviceId', () {
      final unreg = DeviceIdentity.initial('uuid-1');
      expect(unreg.isRegistered, isFalse);

      final reg = unreg.copyWith(
        deviceId: 'tb-dev-uuid-9999',
        assignedDid: '+91 80 4736 1234',
      );
      expect(reg.isRegistered, isTrue);
      expect(reg.statusLabel, equals('Registered'));
    });

    test('copyWith preserves existing fields when not overridden', () {
      final now = DateTime.now();
      final original = DeviceIdentity(
        installationId: 'inst-1',
        deviceId: 'dev-1',
        assignedDid: '+91 80 4736 0000',
        displayName: 'My Phone',
        deviceToken: 'tb_token_123',
        registeredAt: now,
      );

      final updated = original.copyWith(displayName: 'Renamed Phone');
      expect(updated.installationId, equals('inst-1'));
      expect(updated.deviceId, equals('dev-1'));
      expect(updated.displayName, equals('Renamed Phone'));
      expect(updated.deviceToken, equals('tb_token_123'));
      expect(updated.registeredAt, equals(now));
    });

    test('JSON serialization round-trip preserves all fields', () {
      final now = DateTime.utc(2026, 11, 23, 10, 0, 0);
      final original = DeviceIdentity(
        installationId: 'c2e84820-2c75-4702-8610-1845184285b0',
        deviceId: 'tb-dev-4a11-85b9-ef7f26d24660',
        assignedDid: 'TalkBridge bridge number — pending allocation',
        displayName: 'Demo Android Device',
        deviceToken: 'tb_dev_4a11_abcdef123456',
        registeredAt: now,
        lastSeenAt: now,
      );

      final json = original.toJson();
      final restored = DeviceIdentity.fromJson(json);

      expect(restored.installationId, equals(original.installationId));
      expect(restored.deviceId, equals(original.deviceId));
      expect(restored.assignedDid, equals(original.assignedDid));
      expect(restored.displayName, equals(original.displayName));
      expect(restored.deviceToken, equals(original.deviceToken));
      expect(restored.registeredAt, equals(now));
      expect(restored.lastSeenAt, equals(now));
    });

    test('Equality and hashCode match for identical instances', () {
      final a = DeviceIdentity.initial('inst-same');
      final b = DeviceIdentity.initial('inst-same');
      final c = DeviceIdentity.initial('inst-different');

      expect(a, equals(b));
      expect(a.hashCode, equals(b.hashCode));
      expect(a, isNot(equals(c)));
    });
  });
}
