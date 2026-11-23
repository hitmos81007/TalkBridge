import '../models/language_preferences.dart';
import 'preferences_repository.dart';

/// In-memory fake implementation of [PreferencesRepository] for unit & widget tests.
class FakePreferencesRepository implements PreferencesRepository {
  LanguagePreferences _preferences;
  bool shouldFailLoad;
  bool shouldFailSave;
  String? rawCorruptedData;

  FakePreferencesRepository({
    LanguagePreferences? initialPreferences,
    this.shouldFailLoad = false,
    this.shouldFailSave = false,
    this.rawCorruptedData,
  }) : _preferences = initialPreferences ?? LanguagePreferences.initial;

  @override
  Future<LanguagePreferences> loadPreferences() async {
    if (shouldFailLoad) {
      throw Exception('Simulated storage failure on loadPreferences');
    }
    if (rawCorruptedData != null) {
      return LanguagePreferences.fromJson(rawCorruptedData);
    }
    return _preferences;
  }

  @override
  Future<void> savePreferences(LanguagePreferences preferences) async {
    if (shouldFailSave) {
      throw Exception('Simulated storage failure on savePreferences');
    }
    _preferences = preferences;
  }

  @override
  Future<void> clear() async {
    _preferences = LanguagePreferences.initial;
    rawCorruptedData = null;
  }
}
