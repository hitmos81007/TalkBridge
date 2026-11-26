import 'package:flutter/foundation.dart';
import '../models/language_preferences.dart';
import '../services/preferences_repository.dart';

enum PreferencesState {
  initial,
  loading,
  loaded,
  error,
}

/// Controller managing language preferences and onboarding state.
/// Reactively notifies UI listeners across Call and Settings screens.
class PreferencesController extends ChangeNotifier {
  final PreferencesRepository repository;

  LanguagePreferences _preferences = LanguagePreferences.initial;
  PreferencesState _state = PreferencesState.initial;
  String? _errorMessage;

  PreferencesController({required this.repository});

  LanguagePreferences get preferences => _preferences;
  PreferencesState get state => _state;
  bool get isLoading => _state == PreferencesState.loading;
  bool get isLoaded => _state == PreferencesState.loaded;
  bool get hasError => _state == PreferencesState.error;
  String? get errorMessage => _errorMessage;

  String get myLanguage => _preferences.myLanguage;
  String get otherLanguage => _preferences.otherLanguage;
  bool get onboardingCompleted => _preferences.onboardingCompleted;
  bool get saveLocalTranscripts => _preferences.saveLocalTranscripts;

  LanguageInfo get myLanguageInfo => _preferences.myLanguageInfo;
  LanguageInfo get otherLanguageInfo => _preferences.otherLanguageInfo;

  /// Loads preferences from repository on startup.
  Future<void> load() async {
    _state = PreferencesState.loading;
    _errorMessage = null;
    notifyListeners();

    try {
      _preferences = await repository.loadPreferences();
      _state = PreferencesState.loaded;
    } catch (e) {
      _state = PreferencesState.error;
      _errorMessage = 'Could not load preferences. Using default settings.';
      _preferences = LanguagePreferences.initial;
    } finally {
      notifyListeners();
    }
  }

  /// Updates language pair and persists immediately.
  Future<void> updateLanguages({
    required String myLanguage,
    required String otherLanguage,
  }) async {
    try {
      final updated = _preferences.copyWith(
        myLanguage: myLanguage,
        otherLanguage: otherLanguage,
      );
      _preferences = updated;
      _errorMessage = null;
      notifyListeners();
      await repository.savePreferences(updated);
    } catch (e) {
      _errorMessage = 'Failed to save language preferences: $e';
      notifyListeners();
      rethrow;
    }
  }

  /// Swaps myLanguage and otherLanguage and persists immediately.
  Future<void> swapLanguages() async {
    try {
      final updated = _preferences.swap();
      _preferences = updated;
      _errorMessage = null;
      notifyListeners();
      await repository.savePreferences(updated);
    } catch (e) {
      _errorMessage = 'Failed to swap languages: $e';
      notifyListeners();
      rethrow;
    }
  }

  /// Updates the local transcript save opt-in and persists immediately.
  Future<void> updateSaveLocalTranscripts(bool value) async {
    try {
      final updated = _preferences.copyWith(saveLocalTranscripts: value);
      _preferences = updated;
      _errorMessage = null;
      notifyListeners();
      await repository.savePreferences(updated);
    } catch (e) {
      _errorMessage = 'Failed to save transcript preference: $e';
      notifyListeners();
      rethrow;
    }
  }

  /// Marks onboarding as completed and persists preferences.
  Future<void> completeOnboarding() async {
    try {
      final updated = _preferences.copyWith(onboardingCompleted: true);
      _preferences = updated;
      _errorMessage = null;
      notifyListeners();
      await repository.savePreferences(updated);
    } catch (e) {
      _errorMessage = 'Failed to complete onboarding: $e';
      notifyListeners();
      rethrow;
    }
  }

  /// Resets preferences to initial state.
  Future<void> reset() async {
    _preferences = LanguagePreferences.initial;
    _errorMessage = null;
    notifyListeners();
    await repository.clear();
  }
}
