import 'package:flutter_test/flutter_test.dart';
import 'package:talkbridge/utils/phone_number_validator.dart';

void main() {
  group('PhoneNumberValidator Unit Tests (Hour 14)', () {
    test('1. Valid 10-digit Indian mobile number', () {
      final res = PhoneNumberValidator.validate('9876543210');
      expect(res.isValid, isTrue);
      expect(res.nationalNumber, '9876543210');
      expect(res.normalizedE164, '+919876543210');
      expect(res.formattedDisplay, '+91 98765 43210');
      expect(res.errorMessage, isNull);
    });

    test('2. Valid +91 international-format number', () {
      final res = PhoneNumberValidator.validate('+919876543210');
      expect(res.isValid, isTrue);
      expect(res.normalizedE164, '+919876543210');
      expect(res.nationalNumber, '9876543210');
    });

    test('3. Number with internal and external spaces', () {
      final res1 = PhoneNumberValidator.validate('  98765 43210  ');
      expect(res1.isValid, isTrue);
      expect(res1.normalizedE164, '+919876543210');

      final res2 = PhoneNumberValidator.validate('+91 98765 43210');
      expect(res2.isValid, isTrue);
      expect(res2.normalizedE164, '+919876543210');
    });

    test('4. Number with separators (hyphens, dots, parentheses)', () {
      final res1 = PhoneNumberValidator.validate('+91-98765-43210');
      expect(res1.isValid, isTrue);
      expect(res1.normalizedE164, '+919876543210');

      final res2 = PhoneNumberValidator.validate('(98765) 43210');
      expect(res2.isValid, isTrue);
      expect(res2.normalizedE164, '+919876543210');

      final res3 = PhoneNumberValidator.validate('+91.98765.43210');
      expect(res3.isValid, isTrue);
      expect(res3.normalizedE164, '+919876543210');
    });

    test('5. Number with Indian domestic trunk prefix (0)', () {
      final res1 = PhoneNumberValidator.validate('09876543210');
      expect(res1.isValid, isTrue);
      expect(res1.normalizedE164, '+919876543210');

      final res2 = PhoneNumberValidator.validate('0 98765 43210');
      expect(res2.isValid, isTrue);
      expect(res2.normalizedE164, '+919876543210');
    });

    test('6. Empty and null input', () {
      final res1 = PhoneNumberValidator.validate('');
      expect(res1.isValid, isFalse);
      expect(res1.errorMessage, contains('Please enter'));

      final res2 = PhoneNumberValidator.validate('   ');
      expect(res2.isValid, isFalse);
      expect(res2.errorMessage, contains('Please enter'));

      final res3 = PhoneNumberValidator.validate(null);
      expect(res3.isValid, isFalse);
      expect(res3.errorMessage, contains('Please enter'));
    });

    test('7. Too-short number', () {
      final res1 = PhoneNumberValidator.validate('987654321'); // 9 digits
      expect(res1.isValid, isFalse);
      expect(res1.errorMessage, contains('too short'));

      final res2 = PhoneNumberValidator.validate('+91 98765');
      expect(res2.isValid, isFalse);
      expect(res2.errorMessage, contains('too short'));
    });

    test('8. Too-long number', () {
      final res1 = PhoneNumberValidator.validate('9876543210999'); // 13 digits
      expect(res1.isValid, isFalse);
      expect(res1.errorMessage, contains('too long'));

      final res2 = PhoneNumberValidator.validate('+91 987654321099');
      expect(res2.isValid, isFalse);
      expect(res2.errorMessage, contains('too long'));
    });

    test('9. Invalid mobile starting digit (valid Indian mobile must start with 6, 7, 8, or 9)', () {
      // 5-series (landline / unallocated)
      final res1 = PhoneNumberValidator.validate('5876543210');
      expect(res1.isValid, isFalse);
      expect(res1.errorMessage, contains('must start with 6, 7, 8, or 9'));

      // 1-series (carrier routing / emergency)
      final res2 = PhoneNumberValidator.validate('1876543210');
      expect(res2.isValid, isFalse);
      expect(res2.errorMessage, contains('must start with 6, 7, 8, or 9'));

      // 2-series, 3-series, 4-series
      expect(PhoneNumberValidator.validate('2876543210').isValid, isFalse);
      expect(PhoneNumberValidator.validate('3876543210').isValid, isFalse);
      expect(PhoneNumberValidator.validate('4876543210').isValid, isFalse);

      // Verify valid starting digits: 6, 7, 8, 9
      expect(PhoneNumberValidator.validate('6876543210').isValid, isTrue);
      expect(PhoneNumberValidator.validate('7876543210').isValid, isTrue);
      expect(PhoneNumberValidator.validate('8876543210').isValid, isTrue);
      expect(PhoneNumberValidator.validate('9876543210').isValid, isTrue);
    });

    test('10. Alphabetic input rejection', () {
      final res1 = PhoneNumberValidator.validate('98765abcde');
      expect(res1.isValid, isFalse);
      expect(res1.errorMessage, contains('must only contain digits'));

      final res2 = PhoneNumberValidator.validate('callmeplease');
      expect(res2.isValid, isFalse);
      expect(res2.errorMessage, contains('must only contain digits'));
    });

    test('11. Malformed and non-Indian country codes', () {
      // Non-Indian country code (+1 USA, +44 UK, +92 PK)
      final res1 = PhoneNumberValidator.validate('+19876543210');
      expect(res1.isValid, isFalse);
      expect(res1.errorMessage, contains('Only Indian phone numbers (+91)'));

      final res2 = PhoneNumberValidator.validate('+929876543210');
      expect(res2.isValid, isFalse);
      expect(res2.errorMessage, contains('Only Indian phone numbers (+91)'));

      // Misplaced plus sign
      final res3 = PhoneNumberValidator.validate('9876+543210');
      expect(res3.isValid, isFalse);
      expect(res3.errorMessage, contains('Invalid country code format'));

      // Double plus sign
      final res4 = PhoneNumberValidator.validate('++919876543210');
      expect(res4.isValid, isFalse);
      expect(res4.errorMessage, contains('Invalid country code format'));
    });

    test('12. Duplicate +91 handling and normalization', () {
      // "+91 +91 98765 43210" or "+91919876543210"
      final res1 = PhoneNumberValidator.validate('+91919876543210');
      expect(res1.isValid, isFalse); // Length becomes 12 digits -> too long

      final res2 = PhoneNumberValidator.validate('+91+919876543210');
      expect(res2.isValid, isFalse); // Multiple plus signs rejected cleanly
    });

    test('13. Canonical E.164 output generation', () {
      expect(PhoneNumberValidator.normalizeToE164('9876543210'), '+919876543210');
      expect(PhoneNumberValidator.normalizeToE164('+91 98765 43210'), '+919876543210');
      expect(PhoneNumberValidator.normalizeToE164('09876543210'), '+919876543210');
      expect(PhoneNumberValidator.normalizeToE164('invalid'), isNull);
    });

    test('14. Unsupported extension or special-code input', () {
      // USSD / short codes
      final res1 = PhoneNumberValidator.validate('*121#');
      expect(res1.isValid, isFalse);
      expect(res1.errorMessage, contains('Special codes, extensions'));

      final res2 = PhoneNumberValidator.validate('#123#');
      expect(res2.isValid, isFalse);
      expect(res2.errorMessage, contains('Special codes, extensions'));

      // Phone extensions
      final res3 = PhoneNumberValidator.validate('9876543210 ext 123');
      expect(res3.isValid, isFalse);
      expect(res3.errorMessage, contains('Special codes, extensions'));

      // Emergency short numbers (3 digits, too short)
      final res4 = PhoneNumberValidator.validate('100');
      expect(res4.isValid, isFalse);
      expect(res4.errorMessage, contains('too short'));

      final res5 = PhoneNumberValidator.validate('112');
      expect(res5.isValid, isFalse);
      expect(res5.errorMessage, contains('too short'));
    });

    test('15. Regression: Legitimate Indian mobile numbers whose national 10 digits begin with 91', () {
      // Example: 9187654321 is a 10-digit number starting with 9 (allocated in India)
      // Must NOT be mistaken for duplicate country code
      final raw10 = PhoneNumberValidator.validate('9187654321');
      expect(raw10.isValid, isTrue);
      expect(raw10.nationalNumber, '9187654321');
      expect(raw10.normalizedE164, '+919187654321');
      expect(raw10.formattedDisplay, '+91 91876 54321');

      // International format with +91
      final withPlus91 = PhoneNumberValidator.validate('+919187654321');
      expect(withPlus91.isValid, isTrue);
      expect(withPlus91.nationalNumber, '9187654321');
      expect(withPlus91.normalizedE164, '+919187654321');

      // Formatted with spaces
      final withSpaces = PhoneNumberValidator.validate('+91 91876 54321');
      expect(withSpaces.isValid, isTrue);
      expect(withSpaces.normalizedE164, '+919187654321');

      // Domestic trunk prefix 0
      final withTrunk = PhoneNumberValidator.validate('09187654321');
      expect(withTrunk.isValid, isTrue);
      expect(withTrunk.nationalNumber, '9187654321');
      expect(withTrunk.normalizedE164, '+919187654321');

      // Unprefixed 91 + 10 digits starting with 91 (total 12 digits: 91 + 9187654321)
      final unprefixed12 = PhoneNumberValidator.validate('919187654321');
      expect(unprefixed12.isValid, isTrue);
      expect(unprefixed12.nationalNumber, '9187654321');
      expect(unprefixed12.normalizedE164, '+919187654321');
    });
  });
}
