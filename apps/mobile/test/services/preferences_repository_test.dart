import 'package:flutter_test/flutter_test.dart';
import 'package:talkbridge/controllers/preferences_controller.dart';
import 'package:talkbridge/models/language_preferences.dart';
import 'package:talkbridge/services/fake_preferences_repository.dart';

void main() {
  group('FakePreferencesRepository Unit Tests', () {
    test('Loads default initial preferences when unconfigured', () async {
      final repo = FakePreferencesRepository();
      final prefs = await repo.loadPreferences();

      expect(prefs, equals(LanguagePreferences.initial));
      expect(prefs.myLanguage, 'ta-IN');
      expect(prefs.otherLanguage, 'te-IN');
      expect(prefs.onboardingCompleted, isFalse);
    });

    test('Saves and loads preferences successfully', () async {
      final repo = FakePreferencesRepository();
      const updated = LanguagePreferences(
        myLanguage: 'te-IN',
        otherLanguage: 'ta-IN',
        onboardingCompleted: true,
      );

      await repo.savePreferences(updated);
      final loaded = await repo.loadPreferences();

      expect(loaded, equals(updated));
    });

    test('Throws error when shouldFailLoad or shouldFailSave is set', () async {
      final failLoadRepo = FakePreferencesRepository(shouldFailLoad: true);
      expect(() => failLoadRepo.loadPreferences(), throwsException);

      final failSaveRepo = FakePreferencesRepository(shouldFailSave: true);
      expect(
        () => failSaveRepo.savePreferences(LanguagePreferences.initial),
        throwsException,
      );
    });

    test('Gracefully parses raw corrupted data using model fallbacks', () async {
      final repo = FakePreferencesRepository(rawCorruptedData: '{malformed_json}');
      final loaded = await repo.loadPreferences();
      expect(loaded, equals(LanguagePreferences.initial));
    });

    test('clear() resets repository to initial state', () async {
      final repo = FakePreferencesRepository(
        initialPreferences: const LanguagePreferences(
          myLanguage: 'te-IN',
          otherLanguage: 'ta-IN',
          onboardingCompleted: true,
        ),
      );

      await repo.clear();
      final loaded = await repo.loadPreferences();
      expect(loaded, equals(LanguagePreferences.initial));
    });
  });

  group('PreferencesController Unit Tests', () {
    test('load() transitions to loaded state with valid preferences', () async {
      final repo = FakePreferencesRepository(
        initialPreferences: const LanguagePreferences(
          myLanguage: 'te-IN',
          otherLanguage: 'ta-IN',
          onboardingCompleted: true,
        ),
      );
      final controller = PreferencesController(repository: repo);

      expect(controller.state, PreferencesState.initial);

      await controller.load();

      expect(controller.state, PreferencesState.loaded);
      expect(controller.isLoaded, isTrue);
      expect(controller.isLoading, isFalse);
      expect(controller.hasError, isFalse);
      expect(controller.myLanguage, 'te-IN');
      expect(controller.otherLanguage, 'ta-IN');
      expect(controller.onboardingCompleted, isTrue);
    });

    test('load() handles repository failure and transitions to error state', () async {
      final repo = FakePreferencesRepository(shouldFailLoad: true);
      final controller = PreferencesController(repository: repo);

      await controller.load();

      expect(controller.state, PreferencesState.error);
      expect(controller.hasError, isTrue);
      expect(controller.errorMessage, contains('Could not load preferences'));
      // Recovers with safe defaults
      expect(controller.myLanguage, 'ta-IN');
      expect(controller.otherLanguage, 'te-IN');
    });

    test('updateLanguages() modifies language pair, persists and notifies listeners', () async {
      final repo = FakePreferencesRepository();
      final controller = PreferencesController(repository: repo);
      await controller.load();

      int notifyCount = 0;
      controller.addListener(() => notifyCount++);

      await controller.updateLanguages(myLanguage: 'te-IN', otherLanguage: 'ta-IN');

      expect(controller.myLanguage, 'te-IN');
      expect(controller.otherLanguage, 'ta-IN');
      expect(notifyCount, greaterThan(0));

      final persisted = await repo.loadPreferences();
      expect(persisted.myLanguage, 'te-IN');
      expect(persisted.otherLanguage, 'ta-IN');
    });

    test('swapLanguages() inverts language pair and persists', () async {
      final repo = FakePreferencesRepository();
      final controller = PreferencesController(repository: repo);
      await controller.load();

      expect(controller.myLanguage, 'ta-IN');
      expect(controller.otherLanguage, 'te-IN');

      await controller.swapLanguages();

      expect(controller.myLanguage, 'te-IN');
      expect(controller.otherLanguage, 'ta-IN');

      final persisted = await repo.loadPreferences();
      expect(persisted.myLanguage, 'te-IN');
      expect(persisted.otherLanguage, 'ta-IN');
    });

    test('completeOnboarding() sets onboardingCompleted to true and persists', () async {
      final repo = FakePreferencesRepository();
      final controller = PreferencesController(repository: repo);
      await controller.load();

      expect(controller.onboardingCompleted, isFalse);

      await controller.completeOnboarding();

      expect(controller.onboardingCompleted, isTrue);

      final persisted = await repo.loadPreferences();
      expect(persisted.onboardingCompleted, isTrue);
    });

    test('reset() restores initial preferences', () async {
      final repo = FakePreferencesRepository(
        initialPreferences: const LanguagePreferences(
          myLanguage: 'te-IN',
          otherLanguage: 'ta-IN',
          onboardingCompleted: true,
        ),
      );
      final controller = PreferencesController(repository: repo);
      await controller.load();

      await controller.reset();

      expect(controller.myLanguage, 'ta-IN');
      expect(controller.otherLanguage, 'te-IN');
      expect(controller.onboardingCompleted, isFalse);
    });
  });
}
