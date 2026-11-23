import 'package:shared_preferences/shared_preferences.dart';
import '../models/language_preferences.dart';
import 'preferences_repository.dart';

/// Production implementation of [PreferencesRepository] using [SharedPreferencesAsync].
class LocalPreferencesRepository implements PreferencesRepository {
  static const String preferencesKey = 'talkbridge_preferences_v1';

  final SharedPreferencesAsync _asyncPrefs;

  LocalPreferencesRepository({SharedPreferencesAsync? prefs})
      : _asyncPrefs = prefs ?? SharedPreferencesAsync();

  @override
  Future<LanguagePreferences> loadPreferences() async {
    try {
      final jsonString = await _asyncPrefs.getString(preferencesKey);
      if (jsonString == null || jsonString.trim().isEmpty) {
        return LanguagePreferences.initial;
      }
      return LanguagePreferences.fromJson(jsonString);
    } catch (_) {
      // Graceful fallback to default preferences on read/decode error
      return LanguagePreferences.initial;
    }
  }

  @override
  Future<void> savePreferences(LanguagePreferences preferences) async {
    try {
      await _asyncPrefs.setString(preferencesKey, preferences.toJson());
    } catch (e) {
      // Re-throw or log so controller can surface error if needed
      throw Exception('Failed to persist preferences: $e');
    }
  }

  @override
  Future<void> clear() async {
    try {
      await _asyncPrefs.remove(preferencesKey);
    } catch (_) {
      // Suppress cleanup error
    }
  }
}
