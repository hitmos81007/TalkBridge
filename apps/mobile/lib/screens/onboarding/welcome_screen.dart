import 'package:flutter/material.dart';
import '../../app/app_theme.dart';
import '../../models/language_preferences.dart';
import '../../widgets/preferences_scope.dart';

/// First-run onboarding screen for TalkBridge.
/// Introduces value proposition and allows initial Tamil ↔ Telugu language-pair configuration.
/// Per TRD & Implementation Plan: NO permissions are requested here.
class WelcomeScreen extends StatefulWidget {
  final VoidCallback? onCompleted;

  const WelcomeScreen({
    super.key,
    this.onCompleted,
  });

  @override
  State<WelcomeScreen> createState() => _WelcomeScreenState();
}

class _WelcomeScreenState extends State<WelcomeScreen> {
  String _selectedMyLanguage = LanguagePreferences.defaultMyLanguage;
  String _selectedOtherLanguage = LanguagePreferences.defaultOtherLanguage;
  bool _isSaving = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final controller = PreferencesScope.of(context);
    _selectedMyLanguage = controller.myLanguage;
    _selectedOtherLanguage = controller.otherLanguage;
  }

  void _swapLanguages() {
    setState(() {
      final temp = _selectedMyLanguage;
      _selectedMyLanguage = _selectedOtherLanguage;
      _selectedOtherLanguage = temp;
    });
  }

  void _selectMyLanguage(String code) {
    if (code == _selectedMyLanguage) return;
    setState(() {
      _selectedMyLanguage = code;
      // In v1, other language is automatically the alternate
      _selectedOtherLanguage = (code == LanguageInfo.tamil.code)
          ? LanguageInfo.telugu.code
          : LanguageInfo.tamil.code;
    });
  }

  Future<void> _onContinue() async {
    setState(() => _isSaving = true);
    final controller = PreferencesScope.of(context);

    try {
      await controller.updateLanguages(
        myLanguage: _selectedMyLanguage,
        otherLanguage: _selectedOtherLanguage,
      );
      await controller.completeOnboarding();
      widget.onCompleted?.call();
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text('Failed to save preferences: $e'),
            backgroundColor: AppColors.danger,
          ),
        );
      }
    } finally {
      if (mounted) {
        setState(() => _isSaving = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final otherInfo = LanguageInfo.byCode(_selectedOtherLanguage);

    return Scaffold(
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 24),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const SizedBox(height: 16),
              // App Icon / Logo badge
              Center(
                child: Container(
                  width: 64,
                  height: 64,
                  decoration: BoxDecoration(
                    color: AppColors.raisedSurface,
                    borderRadius: BorderRadius.circular(20),
                    border: Border.all(color: AppColors.border),
                  ),
                  child: const Icon(
                    Icons.translate,
                    color: AppColors.primary,
                    size: 32,
                  ),
                ),
              ),
              const SizedBox(height: 24),

              // Title and Tagline
              const Text(
                'Welcome to TalkBridge',
                textAlign: TextAlign.center,
                style: TextStyle(
                  fontSize: 26,
                  fontWeight: FontWeight.bold,
                  color: AppColors.textPrimary,
                ),
              ),
              const SizedBox(height: 8),
              const Text(
                'Speak your language.\nBe heard in theirs.',
                textAlign: TextAlign.center,
                style: TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.w500,
                  color: AppColors.primary,
                  height: 1.3,
                ),
              ),
              const SizedBox(height: 12),
              const Text(
                'Real-time voice translation for ordinary mobile phone calls. The other person receives a standard phone call on any mobile phone.',
                textAlign: TextAlign.center,
                style: TextStyle(
                  fontSize: 14,
                  color: AppColors.textMuted,
                  height: 1.45,
                ),
              ),
              const SizedBox(height: 32),

              // Language Configuration Card
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      const Text(
                        'CONFIGURE YOUR CALL LANGUAGES',
                        style: TextStyle(
                          fontSize: 11,
                          fontWeight: FontWeight.w600,
                          color: AppColors.textMuted,
                          letterSpacing: 1.1,
                        ),
                      ),
                      const SizedBox(height: 16),

                      // My Language Selector
                      const Text(
                        'I will speak:',
                        style: TextStyle(
                          fontSize: 14,
                          fontWeight: FontWeight.w500,
                          color: AppColors.textPrimary,
                        ),
                      ),
                      const SizedBox(height: 10),
                      Row(
                        children: [
                          Expanded(
                            child: _LanguageOptionChip(
                              info: LanguageInfo.tamil,
                              isSelected: _selectedMyLanguage == LanguageInfo.tamil.code,
                              onTap: () => _selectMyLanguage(LanguageInfo.tamil.code),
                            ),
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: _LanguageOptionChip(
                              info: LanguageInfo.telugu,
                              isSelected: _selectedMyLanguage == LanguageInfo.telugu.code,
                              onTap: () => _selectMyLanguage(LanguageInfo.telugu.code),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 20),

                      // Swap Row
                      Center(
                        child: OutlinedButton.icon(
                          onPressed: _swapLanguages,
                          icon: const Icon(Icons.swap_vert, size: 18),
                          label: const Text('Swap Languages'),
                          style: OutlinedButton.styleFrom(
                            side: const BorderSide(color: AppColors.border),
                            foregroundColor: AppColors.translationActive,
                            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
                          ),
                        ),
                      ),
                      const SizedBox(height: 16),

                      // Other Person Language Display
                      Container(
                        padding: const EdgeInsets.all(14),
                        decoration: BoxDecoration(
                          color: AppColors.surface,
                          borderRadius: BorderRadius.circular(12),
                          border: Border.all(color: AppColors.border),
                        ),
                        child: Row(
                          children: [
                            Container(
                              width: 8,
                              height: 8,
                              decoration: const BoxDecoration(
                                color: AppColors.translationActive,
                                shape: BoxShape.circle,
                              ),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  const Text(
                                    'Other person hears and speaks:',
                                    style: TextStyle(fontSize: 12, color: AppColors.textMuted),
                                  ),
                                  const SizedBox(height: 2),
                                  Text(
                                    otherInfo.displayName,
                                    style: const TextStyle(
                                      fontSize: 15,
                                      fontWeight: FontWeight.w600,
                                      color: AppColors.textPrimary,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 24),

              // Privacy & Offline Notice
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: AppColors.surface,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: AppColors.border),
                ),
                child: const Row(
                  children: [
                    Icon(Icons.lock_outline, color: AppColors.textMuted, size: 18),
                    SizedBox(width: 10),
                    Expanded(
                      child: Text(
                        'Preferences are stored privately on your device and can be changed anytime in Settings.',
                        style: TextStyle(fontSize: 12, color: AppColors.textMuted, height: 1.3),
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 32),

              // Get Started Action Button
              ElevatedButton(
                onPressed: _isSaving ? null : _onContinue,
                child: _isSaving
                    ? const SizedBox(
                        height: 20,
                        width: 20,
                        child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                      )
                    : const Text('Get Started'),
              ),
              const SizedBox(height: 16),
            ],
          ),
        ),
      ),
    );
  }
}

class _LanguageOptionChip extends StatelessWidget {
  final LanguageInfo info;
  final bool isSelected;
  final VoidCallback onTap;

  const _LanguageOptionChip({
    required this.info,
    required this.isSelected,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(12),
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 200),
        padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 10),
        decoration: BoxDecoration(
          color: isSelected ? AppColors.primary.withAlpha(38) : AppColors.surface,
          borderRadius: BorderRadius.circular(12),
          border: Border.all(
            color: isSelected ? AppColors.primary : AppColors.border,
            width: isSelected ? 1.5 : 1,
          ),
        ),
        child: Column(
          children: [
            Text(
              info.nativeName,
              style: TextStyle(
                fontSize: 16,
                fontWeight: FontWeight.bold,
                color: isSelected ? AppColors.primary : AppColors.textPrimary,
              ),
            ),
            const SizedBox(height: 2),
            Text(
              info.englishName,
              style: TextStyle(
                fontSize: 12,
                color: isSelected ? AppColors.textPrimary : AppColors.textMuted,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
