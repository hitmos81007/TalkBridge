import 'package:flutter_test/flutter_test.dart';
import 'package:talkbridge/models/language_preferences.dart';

void main() {
  group('LanguageInfo Unit Tests', () {
    test('Supported languages include Tamil and Telugu', () {
      expect(LanguageInfo.supported.length, 2);
      expect(LanguageInfo.isSupported('ta-IN'), isTrue);
      expect(LanguageInfo.isSupported('te-IN'), isTrue);
      expect(LanguageInfo.isSupported('en-US'), isFalse);
      expect(LanguageInfo.isSupported('hi-IN'), isFalse);
      expect(LanguageInfo.isSupported(''), isFalse);
    });

    test('LanguageInfo metadata has correct display names and native scripts', () {
      final tamil = LanguageInfo.byCode('ta-IN');
      expect(tamil.englishName, 'Tamil');
      expect(tamil.nativeName, 'தமிழ்');
      expect(tamil.displayName, 'தமிழ் (Tamil)');
      expect(tamil.shortCode, 'TA');

      final telugu = LanguageInfo.byCode('te-IN');
      expect(telugu.englishName, 'Telugu');
      expect(telugu.nativeName, 'తెలుగు');
      expect(telugu.displayName, 'తెలుగు (Telugu)');
      expect(telugu.shortCode, 'TE');
    });

    test('byCode falls back gracefully to Tamil for unknown code', () {
      final unknown = LanguageInfo.byCode('unknown-code');
      expect(unknown.code, 'ta-IN');
    });
  });

  group('LanguagePreferences Model Unit Tests', () {
    test('Default preferences adhere to Document 03 specifications', () {
      const prefs = LanguagePreferences.initial;
      expect(prefs.myLanguage, 'ta-IN');
      expect(prefs.otherLanguage, 'te-IN');
      expect(prefs.onboardingCompleted, isFalse);
      expect(prefs.version, 1);
      expect(prefs.myLanguageInfo.englishName, 'Tamil');
      expect(prefs.otherLanguageInfo.englishName, 'Telugu');
    });

    test('swap() inverts myLanguage and otherLanguage correctly', () {
      const initial = LanguagePreferences(
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
        onboardingCompleted: true,
      );

      final swapped = initial.swap();
      expect(swapped.myLanguage, 'te-IN');
      expect(swapped.otherLanguage, 'ta-IN');
      expect(swapped.onboardingCompleted, isTrue);

      final doubleSwapped = swapped.swap();
      expect(doubleSwapped.myLanguage, 'ta-IN');
      expect(doubleSwapped.otherLanguage, 'te-IN');
    });

    test('copyWith() validates language support and throws on invalid codes', () {
      const prefs = LanguagePreferences.initial;

      expect(
        () => prefs.copyWith(myLanguage: 'fr-FR'),
        throwsA(isA<ArgumentError>()),
      );

      expect(
        () => prefs.copyWith(otherLanguage: 'de-DE'),
        throwsA(isA<ArgumentError>()),
      );
    });

    test('copyWith() rejects identical source and target languages', () {
      const prefs = LanguagePreferences.initial;

      expect(
        () => prefs.copyWith(myLanguage: 'ta-IN', otherLanguage: 'ta-IN'),
        throwsA(isA<ArgumentError>()),
      );

      expect(
        () => prefs.copyWith(myLanguage: 'te-IN', otherLanguage: 'te-IN'),
        throwsA(isA<ArgumentError>()),
      );
    });

    test('JSON serialization round-trip succeeds', () {
      const original = LanguagePreferences(
        version: 1,
        myLanguage: 'te-IN',
        otherLanguage: 'ta-IN',
        onboardingCompleted: true,
      );

      final jsonStr = original.toJson();
      final decoded = LanguagePreferences.fromJson(jsonStr);

      expect(decoded, equals(original));
      expect(decoded.myLanguage, 'te-IN');
      expect(decoded.otherLanguage, 'ta-IN');
      expect(decoded.onboardingCompleted, isTrue);
    });

    test('fromJson() gracefully recovers from corrupted or invalid inputs', () {
      expect(LanguagePreferences.fromJson(null), equals(LanguagePreferences.initial));
      expect(LanguagePreferences.fromJson(''), equals(LanguagePreferences.initial));
      expect(LanguagePreferences.fromJson('   '), equals(LanguagePreferences.initial));
      expect(LanguagePreferences.fromJson('{bad_json:'), equals(LanguagePreferences.initial));
      expect(LanguagePreferences.fromJson('["array", "not", "map"]'), equals(LanguagePreferences.initial));

      // JSON with identical languages falls back to default codes
      final identicalJson = '{"version": 1, "my_language": "ta-IN", "other_language": "ta-IN", "onboarding_completed": true}';
      final fallbackIdentical = LanguagePreferences.fromJson(identicalJson);
      expect(fallbackIdentical.myLanguage, 'ta-IN');
      expect(fallbackIdentical.otherLanguage, 'te-IN');
      expect(fallbackIdentical.onboardingCompleted, isTrue);

      // JSON with unknown language codes falls back safely
      final unknownJson = '{"version": 1, "my_language": "es-ES", "other_language": "te-IN", "onboarding_completed": false}';
      final fallbackUnknown = LanguagePreferences.fromJson(unknownJson);
      expect(fallbackUnknown.myLanguage, 'ta-IN');
      expect(fallbackUnknown.otherLanguage, 'te-IN');
    });

    test('Equality and hashCode contract works as expected', () {
      const p1 = LanguagePreferences(myLanguage: 'ta-IN', otherLanguage: 'te-IN', onboardingCompleted: true);
      const p2 = LanguagePreferences(myLanguage: 'ta-IN', otherLanguage: 'te-IN', onboardingCompleted: true);
      const p3 = LanguagePreferences(myLanguage: 'te-IN', otherLanguage: 'ta-IN', onboardingCompleted: true);

      expect(p1, equals(p2));
      expect(p1.hashCode, equals(p2.hashCode));
      expect(p1, isNot(equals(p3)));
    });
  });
}
