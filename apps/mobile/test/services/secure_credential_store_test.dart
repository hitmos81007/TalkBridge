import 'package:flutter_test/flutter_test.dart';
import 'package:talkbridge/services/secure_credential_store.dart';

void main() {
  group('SecureCredentialStore Tests (Checkpoint A)', () {
    test('FakeSecureCredentialStore reads, writes, and deletes values', () async {
      final store = FakeSecureCredentialStore();

      expect(await store.read('test_key'), isNull);

      await store.write('test_key', 'super_secret_value');
      expect(await store.read('test_key'), equals('super_secret_value'));

      await store.delete('test_key');
      expect(await store.read('test_key'), isNull);
    });

    test('deleteAll removes all stored keys', () async {
      final store = FakeSecureCredentialStore(initialValues: {
        'k1': 'v1',
        'k2': 'v2',
      });

      expect(await store.read('k1'), equals('v1'));
      expect(await store.read('k2'), equals('v2'));

      await store.deleteAll();
      expect(await store.read('k1'), isNull);
      expect(await store.read('k2'), isNull);
    });
  });
}
