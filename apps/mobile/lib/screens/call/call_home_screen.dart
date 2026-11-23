import 'package:flutter/material.dart';
import '../../app/app_theme.dart';
import '../../widgets/preferences_scope.dart';

/// Call Home Screen for initiating translated phone calls.
/// Follows Document 03 (App Flow) & Document 04 (Design Brief).
class CallHomeScreen extends StatefulWidget {
  const CallHomeScreen({super.key});

  @override
  State<CallHomeScreen> createState() => _CallHomeScreenState();
}

class _CallHomeScreenState extends State<CallHomeScreen> {
  final TextEditingController _phoneController = TextEditingController(text: '+91 ');

  @override
  void dispose() {
    _phoneController.dispose();
    super.dispose();
  }

  void _onCallPressed() {
    // Honest boundary check: do not simulate a successful call connection
    // before LiveKit Cloud & Exotel SIP are integrated in Phases 3-5.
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
            Text('Telephony Not Configured'),
          ],
        ),
        content: const Text(
          'Live phone call connectivity requires LiveKit Cloud and Exotel SIP trunk integration, scheduled for Phases 3 to 5.\n\nTalkBridge does not simulate fake telephone calls.',
          style: TextStyle(color: AppColors.textMuted, fontSize: 14, height: 1.5),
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
                                Text(
                                  prefs.myLanguageInfo.displayName,
                                  style: const TextStyle(
                                    fontSize: 16,
                                    fontWeight: FontWeight.w600,
                                    color: AppColors.textPrimary,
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
                                Text(
                                  prefs.otherLanguageInfo.displayName,
                                  style: const TextStyle(
                                    fontSize: 16,
                                    fontWeight: FontWeight.w600,
                                    color: AppColors.textPrimary,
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
              const SizedBox(height: 28),

              // Destination Phone Number Entry
              const Text(
                'Enter Destination Number',
                style: TextStyle(
                  fontSize: 14,
                  fontWeight: FontWeight.w600,
                  color: AppColors.textPrimary,
                ),
              ),
              const SizedBox(height: 8),
              TextField(
                controller: _phoneController,
                keyboardType: TextInputType.phone,
                style: const TextStyle(
                  fontSize: 18,
                  fontWeight: FontWeight.w500,
                  letterSpacing: 1.1,
                  color: AppColors.textPrimary,
                ),
                decoration: const InputDecoration(
                  hintText: '+91 98765 43210',
                  prefixIcon: Icon(Icons.dialpad, color: AppColors.textMuted),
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
              const SizedBox(height: 32),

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
