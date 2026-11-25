import 'package:flutter/material.dart';
import '../../app/app_theme.dart';
import '../../controllers/call_controller.dart';
import '../../models/call_state.dart';
import '../../models/language_preferences.dart';

/// Screen representing an active, ringing, or terminating call session.
/// Follows Document 03 (App Flow) & Document 04 (Design Brief).
class ActiveCallScreen extends StatelessWidget {
  final CallController controller;
  final VoidCallback? onReturnHome;

  const ActiveCallScreen({
    super.key,
    required this.controller,
    this.onReturnHome,
  });

  String _formatDuration(Duration duration) {
    final minutes = duration.inMinutes.remainder(60).toString().padLeft(2, '0');
    final seconds = duration.inSeconds.remainder(60).toString().padLeft(2, '0');
    if (duration.inHours > 0) {
      final hours = duration.inHours.toString().padLeft(2, '0');
      return '$hours:$minutes:$seconds';
    }
    return '$minutes:$seconds';
  }

  Color _statusColor(CallStatus status, TranslationMode mode) {
    switch (status) {
      case CallStatus.connectedTranslated:
        return AppColors.translationActive;
      case CallStatus.connectedPassthrough:
        return AppColors.warning;
      case CallStatus.requesting:
      case CallStatus.ringing:
      case CallStatus.connecting:
      case CallStatus.waitingForApp:
        return AppColors.primary;
      case CallStatus.ending:
      case CallStatus.ended:
      case CallStatus.failed:
      case CallStatus.expired:
        return AppColors.danger;
      case CallStatus.idle:
        return AppColors.textMuted;
    }
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: controller,
      builder: (context, _) {
        final session = controller.session;
        final myLangInfo = LanguageInfo.byCode(session.myLanguage);
        final otherLangInfo = LanguageInfo.byCode(session.otherLanguage);
        final isConnected = controller.isConnected;
        final isTerminated = controller.isTerminated;
        final statusColor = _statusColor(session.status, session.translationMode);

        return Scaffold(
          backgroundColor: AppColors.background,
          body: SafeArea(
            child: SingleChildScrollView(
              padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 20),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const SizedBox(height: 8),

                  // Top Header: Direction and Connection Status
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Flexible(
                        child: Container(
                          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                          decoration: BoxDecoration(
                            color: AppColors.surface,
                            borderRadius: BorderRadius.circular(8),
                            border: Border.all(color: AppColors.border),
                          ),
                          child: Text(
                            session.direction == CallDirection.outgoing ? 'Outgoing Call' : 'Incoming Call',
                            style: const TextStyle(fontSize: 12, color: AppColors.textMuted),
                            overflow: TextOverflow.ellipsis,
                          ),
                        ),
                      ),
                      const SizedBox(width: 8),
                      Flexible(
                        child: Container(
                          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                          decoration: BoxDecoration(
                            color: statusColor.withAlpha(38),
                            borderRadius: BorderRadius.circular(8),
                            border: Border.all(color: statusColor, width: 1),
                          ),
                          child: Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Container(
                                width: 8,
                                height: 8,
                                decoration: BoxDecoration(
                                  color: statusColor,
                                  shape: BoxShape.circle,
                                ),
                              ),
                              const SizedBox(width: 6),
                              Flexible(
                                child: Text(
                                  session.status.displayName,
                                  style: TextStyle(
                                    fontSize: 12,
                                    fontWeight: FontWeight.w600,
                                    color: statusColor,
                                  ),
                                  overflow: TextOverflow.ellipsis,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 24),

                  // Counterpart Identifier & Call Duration
                  Center(
                    child: Column(
                      children: [
                        Text(
                          session.counterpartNumber.isEmpty ? 'Unknown Number' : session.counterpartNumber,
                          textAlign: TextAlign.center,
                          style: const TextStyle(
                            fontSize: 26,
                            fontWeight: FontWeight.bold,
                            color: AppColors.textPrimary,
                            letterSpacing: 1.1,
                          ),
                        ),
                        const SizedBox(height: 8),
                        if (isConnected)
                          Text(
                            _formatDuration(session.duration),
                            style: const TextStyle(
                              fontSize: 16,
                              fontWeight: FontWeight.w500,
                              color: AppColors.textMuted,
                              fontFeatures: [FontFeature.tabularFigures()],
                            ),
                          )
                        else
                          Text(
                            session.status.displayName,
                            style: const TextStyle(fontSize: 14, color: AppColors.textMuted),
                          ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 24),

                  // Language Direction Card
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(16),
                      child: Row(
                        children: [
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                const Text('You Speak', style: TextStyle(fontSize: 11, color: AppColors.textMuted)),
                                const SizedBox(height: 4),
                                Text(
                                  myLangInfo.displayName,
                                  style: const TextStyle(
                                    fontSize: 14,
                                    fontWeight: FontWeight.w600,
                                    color: AppColors.textPrimary,
                                  ),
                                ),
                              ],
                            ),
                          ),
                          Container(
                            padding: const EdgeInsets.all(6),
                            decoration: BoxDecoration(
                              color: AppColors.raisedSurface,
                              borderRadius: BorderRadius.circular(8),
                            ),
                            child: const Icon(Icons.sync_alt, color: AppColors.translationActive, size: 18),
                          ),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.end,
                              children: [
                                const Text('Counterpart Hears', style: TextStyle(fontSize: 11, color: AppColors.textMuted)),
                                const SizedBox(height: 4),
                                Text(
                                  otherLangInfo.displayName,
                                  style: const TextStyle(
                                    fontSize: 14,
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
                  ),
                  const SizedBox(height: 16),

                  // Failure / Expiration Banner
                  if (session.isFailed)
                    Container(
                      margin: const EdgeInsets.only(bottom: 16),
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: AppColors.danger.withAlpha(38),
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(color: AppColors.danger),
                      ),
                      child: Row(
                        children: [
                          const Icon(Icons.error_outline, color: AppColors.danger, size: 20),
                          const SizedBox(width: 10),
                          Expanded(
                            child: Text(
                              session.errorMessage ?? 'Call connection failed.',
                              style: const TextStyle(fontSize: 13, color: AppColors.textPrimary),
                            ),
                          ),
                        ],
                      ),
                    )
                  else if (session.isExpired)
                    Container(
                      margin: const EdgeInsets.only(bottom: 16),
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: AppColors.warning.withAlpha(38),
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(color: AppColors.warning),
                      ),
                      child: const Row(
                        children: [
                          Icon(Icons.timer_off_outlined, color: AppColors.warning, size: 20),
                          SizedBox(width: 10),
                          Expanded(
                            child: Text(
                              'The call invitation expired before it was answered.',
                              style: TextStyle(fontSize: 13, color: AppColors.textPrimary),
                            ),
                          ),
                        ],
                      ),
                    ),

                  // Live Captions Area (Reserved for Phase 6 AI Pipeline)
                  Card(
                    child: Container(
                      constraints: const BoxConstraints(minHeight: 120),
                      padding: const EdgeInsets.all(16),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              const Text(
                                'LIVE CAPTIONS',
                                style: TextStyle(
                                  fontSize: 11,
                                  fontWeight: FontWeight.w600,
                                  color: AppColors.textMuted,
                                  letterSpacing: 1.1,
                                ),
                              ),
                              Icon(
                                Icons.subtitles_outlined,
                                size: 16,
                                color: controller.isTranslated ? AppColors.translationActive : AppColors.textMuted,
                              ),
                            ],
                          ),
                          const SizedBox(height: 16),
                          Center(
                            child: Padding(
                              padding: const EdgeInsets.symmetric(horizontal: 16),
                              child: Text(
                                controller.isTranslated
                                    ? 'AI translation active. Live spoken turns will appear here once audio pipeline is connected in Phase 6.'
                                    : 'Call connected in pass-through mode. Tap "Start Translation" below to activate real-time speech translation.',
                                textAlign: TextAlign.center,
                                style: const TextStyle(
                                  fontSize: 13,
                                  color: AppColors.textMuted,
                                  height: 1.45,
                                ),
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(height: 24),

                  // Translation Mode Control Action (Translate / Pause)
                  if (!isTerminated) ...[
                    if (controller.isTranslated)
                      ElevatedButton.icon(
                        onPressed: session.isPendingOperation
                            ? null
                            : () => controller.requestPauseTranslation(),
                        icon: session.isPendingOperation
                            ? const SizedBox(
                                width: 16,
                                height: 16,
                                child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                              )
                            : const Icon(Icons.pause, size: 20),
                        label: Text(
                          session.isPendingOperation ? 'Returning to normal audio...' : 'Pause Translation (Normal Audio)',
                          overflow: TextOverflow.ellipsis,
                        ),
                        style: ElevatedButton.styleFrom(
                          backgroundColor: AppColors.warning,
                          foregroundColor: Colors.black,
                          minimumSize: const Size(double.infinity, 50),
                        ),
                      )
                    else
                      ElevatedButton.icon(
                        onPressed: (!isConnected || session.isPendingOperation)
                            ? null
                            : () => controller.requestTranslate(),
                        icon: session.isPendingOperation
                            ? const SizedBox(
                                width: 16,
                                height: 16,
                                child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                              )
                            : const Icon(Icons.translate, size: 20),
                        label: Text(
                          session.isPendingOperation
                              ? 'Switching language bridge...'
                              : isConnected
                                  ? 'Start Translation'
                                  : 'Translation available when connected',
                          overflow: TextOverflow.ellipsis,
                        ),
                        style: ElevatedButton.styleFrom(
                          backgroundColor: AppColors.translationActive,
                          foregroundColor: Colors.black,
                          minimumSize: const Size(double.infinity, 50),
                        ),
                      ),
                    const SizedBox(height: 20),
                  ],

                  // Secondary Audio Route Controls (Mute & Speakerphone)
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                    children: [
                      Expanded(
                        child: _AudioButton(
                          icon: controller.isMicrophoneMuted ? Icons.mic_off : Icons.mic_off_outlined,
                          label: controller.isMicrophoneMuted ? 'Muted' : 'Mute',
                          isPending: controller.liveKitService == null,
                          unavailableReason: 'Microphone mute control pending Phase 3 audio integration',
                          onPressed: () {
                            if (controller.liveKitService == null) {
                              ScaffoldMessenger.of(context).showSnackBar(
                                const SnackBar(
                                  content: Text('Microphone mute control pending Phase 3 audio integration'),
                                  duration: Duration(seconds: 2),
                                  behavior: SnackBarBehavior.floating,
                                ),
                              );
                            } else {
                              controller.toggleMicrophone();
                            }
                          },
                        ),
                      ),
                      Expanded(
                        child: _AudioButton(
                          icon: controller.isSpeakerphoneOn ? Icons.volume_up : Icons.volume_up_outlined,
                          label: controller.isSpeakerphoneOn ? 'Speaker' : 'Earpiece',
                          isPending: controller.liveKitService == null,
                          unavailableReason: 'Speakerphone route control pending Phase 3 audio integration',
                          onPressed: () {
                            if (controller.liveKitService == null) {
                              ScaffoldMessenger.of(context).showSnackBar(
                                const SnackBar(
                                  content: Text('Speakerphone route control pending Phase 3 audio integration'),
                                  duration: Duration(seconds: 2),
                                  behavior: SnackBarBehavior.floating,
                                ),
                              );
                            } else {
                              controller.toggleSpeakerphone();
                            }
                          },
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 24),

                  // Primary End Call / Dismiss Action
                  if (isTerminated)
                    OutlinedButton(
                      onPressed: onReturnHome,
                      style: OutlinedButton.styleFrom(
                        minimumSize: const Size(double.infinity, 50),
                        side: const BorderSide(color: AppColors.border),
                      ),
                      child: const Text('Return to Call Home'),
                    )
                  else
                    ElevatedButton.icon(
                      onPressed: session.status == CallStatus.ending
                          ? null
                          : () {
                              controller.requestEndCall();
                              controller.onCallEnded(reason: 'Disconnected by user');
                            },
                      icon: const Icon(Icons.call_end, size: 22),
                      label: Text(session.status == CallStatus.ending ? 'Ending...' : 'End Call'),
                      style: ElevatedButton.styleFrom(
                        backgroundColor: AppColors.danger,
                        foregroundColor: Colors.white,
                        minimumSize: const Size(double.infinity, 52),
                      ),
                    ),
                  const SizedBox(height: 12),
                ],
              ),
            ),
          ),
        );
      },
    );
  }
}

class _AudioButton extends StatelessWidget {
  final IconData icon;
  final String label;
  final bool isPending;
  final String unavailableReason;
  final VoidCallback onPressed;

  const _AudioButton({
    required this.icon,
    required this.label,
    required this.isPending,
    required this.unavailableReason,
    required this.onPressed,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        IconButton(
          onPressed: onPressed,
          icon: Icon(icon, color: AppColors.textMuted),
          tooltip: isPending ? unavailableReason : label,
          style: IconButton.styleFrom(
            backgroundColor: AppColors.surface,
            minimumSize: const Size(48, 48),
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(16),
              side: const BorderSide(color: AppColors.border),
            ),
          ),
        ),
        const SizedBox(height: 4),
        Text(
          isPending ? '$label (Pending)' : label,
          style: const TextStyle(fontSize: 10, color: AppColors.textMuted),
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
          textAlign: TextAlign.center,
        ),
      ],
    );
  }
}
