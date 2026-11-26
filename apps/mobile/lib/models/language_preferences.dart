import 'dart:convert';

/// Representation of a supported language in TalkBridge.
class LanguageInfo {
  final String code;
  final String englishName;
  final String nativeName;
  final String shortCode;

  const LanguageInfo({
    required this.code,
    required this.englishName,
    required this.nativeName,
    required this.shortCode,
  });

  String get displayName => '$nativeName ($englishName)';

  static const LanguageInfo tamil = LanguageInfo(
    code: 'ta-IN',
    englishName: 'Tamil',
    nativeName: 'தமிழ்',
    shortCode: 'TA',
  );

  static const LanguageInfo telugu = LanguageInfo(
    code: 'te-IN',
    englishName: 'Telugu',
    nativeName: 'తెలుగు',
    shortCode: 'TE',
  );

  static const List<LanguageInfo> supported = [tamil, telugu];

  static bool isSupported(String code) {
    return supported.any((lang) => lang.code == code);
  }

  static LanguageInfo byCode(String code) {
    return supported.firstWhere(
      (lang) => lang.code == code,
      orElse: () => tamil,
    );
  }
}

/// Persistent user language preferences and onboarding state.
/// Follows Document 03 (App Flow) & Document 04 (Design Brief).
class LanguagePreferences {
  final int version;
  final String myLanguage;
  final String otherLanguage;
  final bool onboardingCompleted;
  final bool saveLocalTranscripts;

  static const int currentVersion = 1;
  static const String defaultMyLanguage = 'ta-IN';
  static const String defaultOtherLanguage = 'te-IN';

  const LanguagePreferences({
    this.version = currentVersion,
    this.myLanguage = defaultMyLanguage,
    this.otherLanguage = defaultOtherLanguage,
    this.onboardingCompleted = false,
    this.saveLocalTranscripts = false,
  });

  static const LanguagePreferences initial = LanguagePreferences(
    version: currentVersion,
    myLanguage: defaultMyLanguage,
    otherLanguage: defaultOtherLanguage,
    onboardingCompleted: false,
    saveLocalTranscripts: false,
  );

  LanguageInfo get myLanguageInfo => LanguageInfo.byCode(myLanguage);
  LanguageInfo get otherLanguageInfo => LanguageInfo.byCode(otherLanguage);

  LanguagePreferences copyWith({
    int? version,
    String? myLanguage,
    String? otherLanguage,
    bool? onboardingCompleted,
    bool? saveLocalTranscripts,
  }) {
    final newMy = myLanguage ?? this.myLanguage;
    final newOther = otherLanguage ?? this.otherLanguage;

    if (!LanguageInfo.isSupported(newMy)) {
      throw ArgumentError('Unsupported language code: $newMy');
    }
    if (!LanguageInfo.isSupported(newOther)) {
      throw ArgumentError('Unsupported language code: $newOther');
    }
    if (newMy == newOther) {
      throw ArgumentError('Source and target languages cannot be identical ($newMy)');
    }

    return LanguagePreferences(
      version: version ?? this.version,
      myLanguage: newMy,
      otherLanguage: newOther,
      onboardingCompleted: onboardingCompleted ?? this.onboardingCompleted,
      saveLocalTranscripts: saveLocalTranscripts ?? this.saveLocalTranscripts,
    );
  }

  /// Swaps myLanguage and otherLanguage.
  LanguagePreferences swap() {
    return copyWith(
      myLanguage: otherLanguage,
      otherLanguage: myLanguage,
    );
  }

  Map<String, dynamic> toMap() {
    return {
      'version': version,
      'my_language': myLanguage,
      'other_language': otherLanguage,
      'onboarding_completed': onboardingCompleted,
      'save_local_transcripts': saveLocalTranscripts,
    };
  }

  String toJson() => jsonEncode(toMap());

  /// Safely decodes a JSON map or string. If data is corrupted or invalid,
  /// returns a safe default [LanguagePreferences] object without crashing.
  factory LanguagePreferences.fromMap(Map<String, dynamic>? map) {
    if (map == null) return LanguagePreferences.initial;

    try {
      final myLang = map['my_language'] as String?;
      final otherLang = map['other_language'] as String?;
      final completed = map['onboarding_completed'] as bool? ?? false;
      final saveTranscripts = map['save_local_transcripts'] as bool? ?? false;
      final ver = map['version'] as int? ?? currentVersion;

      // Validate codes and uniqueness
      if (myLang == null ||
          otherLang == null ||
          !LanguageInfo.isSupported(myLang) ||
          !LanguageInfo.isSupported(otherLang) ||
          myLang == otherLang) {
        return LanguagePreferences(
          version: ver,
          myLanguage: defaultMyLanguage,
          otherLanguage: defaultOtherLanguage,
          onboardingCompleted: completed,
          saveLocalTranscripts: saveTranscripts,
        );
      }

      return LanguagePreferences(
        version: ver,
        myLanguage: myLang,
        otherLanguage: otherLang,
        onboardingCompleted: completed,
        saveLocalTranscripts: saveTranscripts,
      );
    } catch (_) {
      return LanguagePreferences.initial;
    }
  }

  factory LanguagePreferences.fromJson(String? jsonString) {
    if (jsonString == null || jsonString.trim().isEmpty) {
      return LanguagePreferences.initial;
    }
    try {
      final decoded = jsonDecode(jsonString);
      if (decoded is Map<String, dynamic>) {
        return LanguagePreferences.fromMap(decoded);
      }
      return LanguagePreferences.initial;
    } catch (_) {
      return LanguagePreferences.initial;
    }
  }

  @override
  bool operator ==(Object other) {
    if (identical(this, other)) return true;
    return other is LanguagePreferences &&
        other.version == version &&
        other.myLanguage == myLanguage &&
        other.otherLanguage == otherLanguage &&
        other.onboardingCompleted == onboardingCompleted;
  }

  @override
  int get hashCode => Object.hash(version, myLanguage, otherLanguage, onboardingCompleted);

  @override
  String toString() {
    return 'LanguagePreferences(version: $version, myLanguage: $myLanguage, otherLanguage: $otherLanguage, onboardingCompleted: $onboardingCompleted)';
  }
}
