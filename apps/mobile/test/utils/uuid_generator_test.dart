import 'package:flutter_test/flutter_test.dart';
import 'package:talkbridge/utils/uuid_generator.dart';

void main() {
  group('UUID v4 Generator Unit Tests (Hour 16)', () {
    final uuidRegex = RegExp(
      r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$',
    );

    test('generateUuidV4 produces valid RFC 4122 UUID v4 strings', () {
      for (int i = 0; i < 50; i++) {
        final id = generateUuidV4();
        expect(uuidRegex.hasMatch(id), isTrue,
            reason: 'Generated UUID "$id" does not match UUID v4 format');
        expect(id.length, equals(36));
        expect(id[14], equals('4')); // Version 4
        expect(['8', '9', 'a', 'b'].contains(id[19]), isTrue); // Variant
      }
    });

    test('Subsequent invocations generate unique identifiers', () {
      final set = <String>{};
      for (int i = 0; i < 100; i++) {
        final id = generateUuidV4();
        expect(set.contains(id), isFalse, reason: 'Collision detected: $id');
        set.add(id);
      }
      expect(set.length, equals(100));
    });
  });
}
