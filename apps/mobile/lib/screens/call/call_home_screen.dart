import 'package:flutter/material.dart';
import '../../app/app_theme.dart';
import '../../utils/phone_number_validator.dart';
import '../../widgets/dialpad.dart';
import '../../widgets/preferences_scope.dart';

/// Call Home Screen for initiating translated phone calls.
/// Follows Document 03 (App Flow) & Document 04 (Design Brief).
class CallHomeScreen extends StatefulWidget {
  const CallHomeScreen({super.key});

  @override
  State<CallHomeScreen> createState() => _CallHomeScreenState();
}

class _CallHomeScreenState extends State<CallHomeScreen> {
  final TextEditingController _phoneController = TextEditingController();
  PhoneNumberValidationResult? _validationResult;
  bool _hasAttemptedCall = false;
  bool _showDialpad = false;

  @override
  void initState() {
    super.initState();
    _phoneController.addListener(_onPhoneChanged);
  }

  @override
  void dispose() {
    _phoneController.removeListener(_onPhoneChanged);
    _phoneController.dispose();
    super.dispose();
  }

  void _onPhoneChanged() {
    final text = _phoneController.text;
    setState(() {
      _validationResult = text.trim().isEmpty ? null : PhoneNumberValidator.validate(text);
    });
  }

  void _onDigitPressed(String digit) {
    final text = _phoneController.text;
    final selection = _phoneController.selection;

    if (selection.isValid && selection.start >= 0) {
      final newText = text.replaceRange(selection.start, selection.end, digit);
      _phoneController.value = TextEditingValue(
        text: newText,
        selection: TextSelection.collapsed(offset: selection.start + digit.length),
      );
    } else {
      _phoneController.text = text + digit;
    }
  }

  void _onBackspacePressed() {
    final text = _phoneController.text;
    final selection = _phoneController.selection;

    if (text.isEmpty) return;

    if (selection.isValid && selection.start > 0) {
      final start = selection.isCollapsed ? selection.start - 1 : selection.start;
      final newText = text.replaceRange(start, selection.end, '');
      _phoneController.value = TextEditingValue(
        text: newText,
        selection: TextSelection.collapsed(offset: start),
      );
    } else {
      _phoneController.text = text.substring(0, text.length - 1);
    }
  }

  void _onClearPressed() {
    _phoneController.clear();
  }

  void _onCallPressed() {
    final result = PhoneNumberValidator.validate(_phoneController.text);
    setState(() {
      _hasAttemptedCall = true;
      _validationResult = result;
    });

    if (!result.isValid) {
      // Do not attempt call initiation. Inline error is displayed.
      return;
    }

    // Honest boundary check: do not simulate a successful call connection
    // before LiveKit Cloud & Exotel SIP are integrated in Phases 3-5.
    final formatted = result.formattedDisplay ?? result.rawInput ?? '';
    final e164 = result.normalizedE164 ?? '';

    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: AppColors.surface,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(16),
          side: const BorderSide(color: AppColors.border),
        ),
        title: const Row(
          children: [
            Icon(Icons.info_outline, color: AppColors.warning),
            SizedBox(width: 12),
            Expanded(child: Text('Telephony Not Configured')),
          ],
        ),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'Live phone call connectivity requires LiveKit Cloud and Exotel SIP trunk integration, scheduled for Phases 3 to 5.\n\nTalkBridge does not simulate fake telephone calls.',
              style: TextStyle(color: AppColors.textMuted, fontSize: 14, height: 1.5),
            ),
            const SizedBox(height: 16),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: AppColors.raisedSurface,
                borderRadius: BorderRadius.circular(8),
                border: Border.all(color: AppColors.border),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'Validated Destination:',
                    style: TextStyle(fontSize: 11, color: AppColors.textMuted, fontWeight: FontWeight.w600),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    '$formatted  ($e164)',
                    style: const TextStyle(fontSize: 14, color: AppColors.primary, fontWeight: FontWeight.bold),
                  ),
                ],
              ),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(),
            child: const Text('Understood', style: TextStyle(color: AppColors.primary)),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final prefs = PreferencesScope.of(context);
    final isInvalid = _hasAttemptedCall && (_validationResult == null || !_validationResult!.isValid);
    final isValid = _validationResult != null && _validationResult!.isValid;

    return Scaffold(
      appBar: AppBar(
        title: const Text('TalkBridge'),
      ),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              // Branding & Tagline
              const Text(
                'Speak your language.\nBe heard in theirs.',
                style: TextStyle(
                  fontSize: 26,
                  fontWeight: FontWeight.bold,
                  color: AppColors.textPrimary,
                  height: 1.25,
                ),
              ),
              const SizedBox(height: 8),
              const Text(
                'Real-time voice translation between Tamil and Telugu for ordinary mobile phone calls.',
                style: TextStyle(
                  fontSize: 14,
                  color: AppColors.textMuted,
                  height: 1.4,
                ),
              ),
              const SizedBox(height: 24),

              // Language Pair Pill / Card
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Row(
                    children: [
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text(
                              'My Language',
                              style: TextStyle(fontSize: 12, color: AppColors.textMuted),
                            ),
                            const SizedBox(height: 4),
                            Row(
                              children: [
                                Container(
                                  width: 8,
                                  height: 8,
                                  decoration: const BoxDecoration(
                                    color: AppColors.primary,
                                    shape: BoxShape.circle,
                                  ),
                                ),
                                const SizedBox(width: 8),
                                Expanded(
                                  child: Text(
                                    prefs.myLanguageInfo.displayName,
                                    overflow: TextOverflow.ellipsis,
                                    style: const TextStyle(
                                      fontSize: 16,
                                      fontWeight: FontWeight.w600,
                                      color: AppColors.textPrimary,
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          ],
                        ),
                      ),
                      Tooltip(
                        message: 'Swap languages',
                        child: InkWell(
                          onTap: () => prefs.swapLanguages(),
                          borderRadius: BorderRadius.circular(12),
                          child: Container(
                            padding: const EdgeInsets.all(8),
                            decoration: BoxDecoration(
                              color: AppColors.raisedSurface,
                              borderRadius: BorderRadius.circular(12),
                            ),
                            child: const Icon(
                              Icons.swap_horiz,
                              color: AppColors.translationActive,
                              size: 20,
                            ),
                          ),
                        ),
                      ),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.end,
                          children: [
                            const Text(
                              'Other Person',
                              style: TextStyle(fontSize: 12, color: AppColors.textMuted),
                            ),
                            const SizedBox(height: 4),
                            Row(
                              mainAxisAlignment: MainAxisAlignment.end,
                              children: [
                                Expanded(
                                  child: Text(
                                    prefs.otherLanguageInfo.displayName,
                                    textAlign: TextAlign.end,
                                    overflow: TextOverflow.ellipsis,
                                    style: const TextStyle(
                                      fontSize: 16,
                                      fontWeight: FontWeight.w600,
                                      color: AppColors.textPrimary,
                                    ),
                                  ),
                                ),
                                const SizedBox(width: 8),
                                Container(
                                  width: 8,
                                  height: 8,
                                  decoration: const BoxDecoration(
                                    color: AppColors.translationActive,
                                    shape: BoxShape.circle,
                                  ),
                                ),
                              ],
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 24),

              // Destination Phone Number Entry Section
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  const Text(
                    'Enter Destination Number',
                    style: TextStyle(
                      fontSize: 14,
                      fontWeight: FontWeight.w600,
                      color: AppColors.textPrimary,
                    ),
                  ),
                  TextButton.icon(
                    onPressed: () {
                      setState(() => _showDialpad = !_showDialpad);
                    },
                    icon: Icon(
                      _showDialpad ? Icons.keyboard_outlined : Icons.dialpad_outlined,
                      size: 16,
                      color: AppColors.primary,
                    ),
                    label: Text(
                      _showDialpad ? 'Keyboard' : 'Dialpad',
                      style: const TextStyle(fontSize: 12, color: AppColors.primary),
                    ),
                    style: TextButton.styleFrom(
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                      visualDensity: VisualDensity.compact,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 8),

              // Phone Number Input Field with +91 Country Indicator
              TextField(
                controller: _phoneController,
                keyboardType: TextInputType.phone,
                style: const TextStyle(
                  fontSize: 18,
                  fontWeight: FontWeight.w600,
                  letterSpacing: 1.1,
                  color: AppColors.textPrimary,
                ),
                decoration: InputDecoration(
                  hintText: '98765 43210',
                  prefixIcon: Padding(
                    padding: const EdgeInsets.only(left: 12, right: 8),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        const Text(
                          '🇮🇳 +91',
                          style: TextStyle(
                            fontSize: 15,
                            fontWeight: FontWeight.bold,
                            color: AppColors.textPrimary,
                          ),
                        ),
                        const SizedBox(width: 8),
                        Container(
                          width: 1,
                          height: 22,
                          color: AppColors.border,
                        ),
                      ],
                    ),
                  ),
                  suffixIcon: _phoneController.text.isNotEmpty
                      ? IconButton(
                          icon: const Icon(Icons.clear, color: AppColors.textMuted, size: 20),
                          tooltip: 'Clear',
                          onPressed: _onClearPressed,
                        )
                      : null,
                ),
              ),
              const SizedBox(height: 6),

              // Inline Validation Feedback
              if (isValid)
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 2),
                  child: Row(
                    children: [
                      const Icon(Icons.check_circle, color: AppColors.translationActive, size: 16),
                      const SizedBox(width: 6),
                      Expanded(
                        child: Text(
                          'Valid number (${_validationResult!.formattedDisplay})',
                          style: const TextStyle(
                            color: AppColors.translationActive,
                            fontSize: 12,
                            fontWeight: FontWeight.w500,
                          ),
                        ),
                      ),
                    ],
                  ),
                )
              else if (isInvalid)
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 2),
                  child: Row(
                    children: [
                      const Icon(Icons.error_outline, color: AppColors.danger, size: 16),
                      const SizedBox(width: 6),
                      Expanded(
                        child: Text(
                          _validationResult?.errorMessage ?? 'Please enter a valid 10-digit Indian mobile number.',
                          style: const TextStyle(
                            color: AppColors.danger,
                            fontSize: 12,
                            fontWeight: FontWeight.w500,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),

              // Optional On-Screen Dialpad
              if (_showDialpad) ...[
                const SizedBox(height: 16),
                Dialpad(
                  onDigitPressed: _onDigitPressed,
                  onBackspacePressed: _onBackspacePressed,
                  onClearPressed: _onClearPressed,
                ),
              ],
              const SizedBox(height: 16),

              // Caller ID Notice (Design Brief Document 04)
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                decoration: BoxDecoration(
                  color: AppColors.surface,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: AppColors.border),
                ),
                child: const Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Icon(Icons.call_split, color: AppColors.textMuted, size: 18),
                    SizedBox(width: 10),
                    Expanded(
                      child: Text(
                        'Caller ID: Counterpart will receive a phone call from TalkBridge\'s verified telephone bridge number (+91 80 4736 xxxx), not your personal phone SIM.',
                        style: TextStyle(fontSize: 12, color: AppColors.textMuted, height: 1.35),
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 12),

              // Helper Notice
              const Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(Icons.check_circle_outline, color: AppColors.textMuted, size: 16),
                  SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      'The other person receives a normal phone call. They do not need TalkBridge or mobile internet.',
                      style: TextStyle(fontSize: 12, color: AppColors.textMuted, height: 1.3),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 24),

              // Primary Call Action
              ElevatedButton.icon(
                onPressed: _onCallPressed,
                icon: const Icon(Icons.phone_in_talk, size: 20),
                label: const Text('Call with Translation'),
              ),
              const SizedBox(height: 16),

              // Status Banner
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                decoration: BoxDecoration(
                  color: AppColors.surface,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: AppColors.border),
                ),
                child: const Row(
                  children: [
                    Icon(Icons.cell_tower, color: AppColors.warning, size: 18),
                    SizedBox(width: 10),
                    Expanded(
                      child: Text(
                        'Telephony bridge not connected (Phase 4 integration pending)',
                        style: TextStyle(fontSize: 12, color: AppColors.textMuted),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
