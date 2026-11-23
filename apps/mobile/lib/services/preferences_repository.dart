import '../models/language_preferences.dart';

/// Abstract contract for persisting and retrieving user preferences.
abstract class PreferencesRepository {
  /// Loads saved user preferences, returning safe defaults if none exist
  /// or if the stored data is invalid/corrupted.
  Future<LanguagePreferences> loadPreferences();

  /// Persists user preferences to local storage.
  Future<void> savePreferences(LanguagePreferences preferences);

  /// Clears stored preferences (resets to defaults).
  Future<void> clear();
}
