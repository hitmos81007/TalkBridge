import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:geolocator/geolocator.dart';
import 'package:url_launcher/url_launcher.dart';
import '../../app/app_theme.dart';
import '../../controllers/call_controller.dart';
import '../../models/call_state.dart';
import '../../models/language_preferences.dart';
import '../../services/call_service.dart';
import '../../services/permission_service.dart';

// Native channel for sharing text via Android Intent (share_plus removed due to win32 conflict).
const _shareChannel = MethodChannel('com.talkbridge/share');

/// Screen representing an active, ringing, waiting, or terminating call session
/// for both Mode A (Internet Call) and Mode B (Regular Number Call).
class ActiveCallScreen extends StatefulWidget {
  final CallController controller;
  final CallService? callService;
  final VoidCallback? onReturnHome;

  const ActiveCallScreen({
    super.key,
    required this.controller,
    this.callService,
    this.onReturnHome,
  });

  @override
  State<ActiveCallScreen> createState() => _ActiveCallScreenState();
}

class _ActiveCallScreenState extends State<ActiveCallScreen> {
  Timer? _syncTimer;
  bool _isSyncing = false;

  @override
  void initState() {
    super.initState();
    _maybeStartStatusSync();
  }

  @override
  void dispose() {
    _syncTimer?.cancel();
    super.dispose();
  }

  void _maybeStartStatusSync() {
    final callId = widget.controller.session.callId;
    if (widget.callService == null || widget.callService is UnavailableCallService) {
      return;
    }
    if (callId == null || callId.isEmpty || widget.controller.isTerminated) {
      return;
    }
    _syncTimer = Timer.periodic(const Duration(seconds: 2), (_) => _syncOnce());
  }

  Future<void> _syncOnce() async {
    final svc = widget.callService;
    final callId = widget.controller.session.callId;
    if (svc == null || callId == null || callId.isEmpty || _isSyncing || widget.controller.isTerminated) {
      return;
    }
    _isSyncing = true;
    try {
      final dto = await svc.fetchCallSession(
        callId,
        callType: widget.controller.callType.apiValue,
      );
      if (!mounted) return;
      widget.controller.syncFromBackend(
        backendStatus: dto.status,
        mode: dto.mode,
        isWorkerReady: dto.workerStatus == 'ready',
        callerConsented: dto.callerConsented,
        peerConsented: dto.peerConsented,
        endReason: dto.endReason,
      );
      if (widget.controller.isTerminated) {
        _syncTimer?.cancel();
      }
    } catch (_) {
      // Transient polling errors do not terminate an active call.
    } finally {
      _isSyncing = false;
    }
  }

  Future<void> _onStartTranslationPressed() async {
    final svc = widget.callService;
    final callId = widget.controller.session.callId;

    // Preserve unit-test driven direct controller flow when no backend service injected
    if (svc == null || callId == null || callId.isEmpty) {
      widget.controller.requestTranslate();
      return;
    }

    // Checkpoint 6: Mandatory explicit AI translation consent disclosure before enabling
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: AppColors.surface,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(16),
          side: const BorderSide(color: AppColors.border),
        ),
        title: const Row(
          children: [
            Icon(Icons.record_voice_over_outlined, color: AppColors.translationActive),
            SizedBox(width: 10),
            Expanded(child: Text('AI Translation Consent')),
          ],
        ),
        content: Text(
          widget.controller.callType == CallType.internet
              ? 'Real-time AI speech interpretation (Tamil <-> Telugu) will process live call audio in memory without server storage.\n\nBoth participants must confirm AI consent before translated speech begins.'
              : 'An audible AI voice-translation disclosure must play to the telephone participant before interpreted audio begins.',
          style: const TextStyle(color: AppColors.textMuted, fontSize: 13, height: 1.45),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: const Text('Keep Normal Audio'),
          ),
          ElevatedButton(
            onPressed: () => Navigator.of(ctx).pop(true),
            style: ElevatedButton.styleFrom(
              backgroundColor: AppColors.translationActive,
              foregroundColor: Colors.black,
            ),
            child: const Text('Confirm & Start'),
          ),
        ],
      ),
    );

    if (confirmed != true || !mounted) return;

    try {
      if (widget.controller.callType == CallType.internet) {
        final consent = await svc.submitInternetConsent(callId, consented: true);
        widget.controller.syncFromBackend(
          backendStatus: consent.session.status,
          mode: consent.session.mode,
          isWorkerReady: consent.session.workerStatus == 'ready',
          callerConsented: consent.callerConsented,
          peerConsented: consent.peerConsented,
        );
        if (!consent.bothConsented) {
          if (mounted) {
            ScaffoldMessenger.of(context).showSnackBar(
              const SnackBar(
                content: Text('Consent recorded. Waiting for the other participant to confirm AI translation consent.'),
                behavior: SnackBarBehavior.floating,
              ),
            );
          }
          return;
        }
      }
      await svc.requestTranslationActivation(callId);
    } on CallServiceException catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(e.message),
            backgroundColor: AppColors.danger,
            behavior: SnackBarBehavior.floating,
          ),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text('Translation could not start: $e'),
            behavior: SnackBarBehavior.floating,
          ),
        );
      }
    }
  }

  Future<void> _onPauseTranslationPressed() async {
    final svc = widget.callService;
    final callId = widget.controller.session.callId;
    if (svc == null || callId == null || callId.isEmpty) {
      widget.controller.requestPauseTranslation();
      return;
    }
    try {
      await svc.requestTranslationPause(callId);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Pause error: $e'), behavior: SnackBarBehavior.floating),
        );
      }
    }
  }

  Future<void> _onEndCallPressed() async {
    final svc = widget.callService;
    final callId = widget.controller.session.callId;
    final invId = widget.controller.session.invitationId;

    if (svc != null && svc is! UnavailableCallService && callId != null && callId.isNotEmpty) {
      try {
        if (widget.controller.callType == CallType.internet &&
            widget.controller.status == CallStatus.waitingForApp &&
            widget.controller.direction == CallDirection.outgoing &&
            invId != null) {
          await svc.cancelInternetInvitation(invId);
          widget.controller.onCallEnded(reason: 'Invitation cancelled');
          return;
        }
        await svc.endDualCall(
          callId: callId,
          callType: widget.controller.callType.apiValue,
        );
        return;
      } catch (_) {
        // Always still clean up local state cleanly on hangup
      }
    }
    widget.controller.requestEndCall();
    widget.controller.onCallEnded(reason: 'Disconnected by user');
  }

  /// Obtains the current GPS fix (requires location permission) and presents the
  /// user with options to share the precise Google Maps link via Android share
  /// sheet or copy it to the clipboard. Location is never stored persistently.
  Future<void> _onShareLocationPressed() async {
    if (!mounted) return;

    // 1. Check/request Android location permission (via injected PermissionService first for testability).
    final perms = widget.controller.permissionService;
    if (perms != null) {
      var status = await perms.checkLocationPermission();
      if (status != AppPermissionStatus.granted) {
        status = await perms.requestLocationPermission();
      }
      if (status != AppPermissionStatus.granted) {
        if (!mounted) return;
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              status == AppPermissionStatus.permanentlyDenied
                  ? 'Location permission is permanently denied. Enable it in System Settings.'
                  : 'Location permission is required to share your map location.',
            ),
            behavior: SnackBarBehavior.floating,
            action: status == AppPermissionStatus.permanentlyDenied
                ? SnackBarAction(
                    label: 'Settings',
                    onPressed: perms.openAppSettings,
                  )
                : null,
          ),
        );
        return;
      }
    } else {
      LocationPermission permission = await Geolocator.checkPermission();
      if (permission == LocationPermission.denied) {
        permission = await Geolocator.requestPermission();
      }
      if (permission == LocationPermission.denied ||
          permission == LocationPermission.deniedForever) {
        if (!mounted) return;
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              permission == LocationPermission.deniedForever
                  ? 'Location permission is permanently denied. Enable it in System Settings.'
                  : 'Location permission is required to share your map location.',
            ),
            behavior: SnackBarBehavior.floating,
            action: permission == LocationPermission.deniedForever
                ? SnackBarAction(
                    label: 'Settings',
                    onPressed: Geolocator.openAppSettings,
                  )
                : null,
          ),
        );
        return;
      }
    }

    // 2. Check if location services (GPS/Network) are enabled.
    final serviceEnabled = await Geolocator.isLocationServiceEnabled();
    if (!serviceEnabled) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Location services are disabled. Enable GPS in device settings.'),
          behavior: SnackBarBehavior.floating,
        ),
      );
      return;
    }

    // Show spinner while acquiring position.
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Row(children: [
          SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white)),
          SizedBox(width: 12),
          Text('Acquiring GPS fix…'),
        ]),
        duration: Duration(seconds: 10),
        behavior: SnackBarBehavior.floating,
      ),
    );

    Position? position;
    try {
      position = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(
          accuracy: LocationAccuracy.high,
          timeLimit: Duration(seconds: 15),
        ),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).hideCurrentSnackBar();
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Could not get GPS fix: $e'),
          behavior: SnackBarBehavior.floating,
        ),
      );
      return;
    }

    if (!mounted) return;
    ScaffoldMessenger.of(context).hideCurrentSnackBar();

    // 3. Build precise Maps URL — coordinates are NEVER persisted.
    final lat = position.latitude.toStringAsFixed(6);
    final lng = position.longitude.toStringAsFixed(6);
    final mapsUrl =
        'https://www.google.com/maps/search/?api=1&query=$lat,$lng';

    // 4. Show bottom sheet with Share / Copy Link options.
    await showModalBottomSheet<void>(
      context: context,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (sheetCtx) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  const Icon(Icons.location_on, color: AppColors.translationActive, size: 20),
                  const SizedBox(width: 8),
                  const Text(
                    'Share Location',
                    style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
                  ),
                  const Spacer(),
                  IconButton(
                    icon: const Icon(Icons.close, size: 20, color: AppColors.textMuted),
                    onPressed: () => Navigator.of(sheetCtx).pop(),
                  ),
                ],
              ),
              const SizedBox(height: 4),
              Text(
                '$lat, $lng',
                style: const TextStyle(fontSize: 12, fontFamily: 'monospace', color: AppColors.textMuted),
              ),
              const SizedBox(height: 4),
              const Text(
                'Your precise location is shared only as a one-time link. It is never stored.',
                style: TextStyle(fontSize: 12, color: AppColors.textMuted, height: 1.4),
              ),
              const SizedBox(height: 20),
              SizedBox(
                width: double.infinity,
                child: ElevatedButton.icon(
                  icon: const Icon(Icons.share, size: 18),
                  label: const Text('Share via Apps'),
                  style: ElevatedButton.styleFrom(
                    backgroundColor: AppColors.primary,
                    foregroundColor: Colors.white,
                  ),
                  onPressed: () async {
                    Navigator.of(sheetCtx).pop();
                    try {
                      await _shareChannel.invokeMethod('shareText', {
                        'text': 'My current location during our TalkBridge call:\n$mapsUrl',
                      });
                    } catch (_) {
                      // Fallback: open in Maps if native share unavailable.
                      final uri = Uri.parse(mapsUrl);
                      if (await canLaunchUrl(uri)) {
                        await launchUrl(uri, mode: LaunchMode.externalApplication);
                      }
                    }
                  },
                ),
              ),
              const SizedBox(height: 10),
              SizedBox(
                width: double.infinity,
                child: OutlinedButton.icon(
                  icon: const Icon(Icons.copy, size: 18),
                  label: const Text('Copy Link'),
                  style: OutlinedButton.styleFrom(
                    side: const BorderSide(color: AppColors.border),
                    foregroundColor: AppColors.translationActive,
                  ),
                  onPressed: () async {
                    Navigator.of(sheetCtx).pop();
                    await Clipboard.setData(ClipboardData(text: mapsUrl));
                    if (mounted) {
                      ScaffoldMessenger.of(context).showSnackBar(
                        const SnackBar(
                          content: Text('Location link copied to clipboard.'),
                          behavior: SnackBarBehavior.floating,
                        ),
                      );
                    }
                  },
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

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
    final controller = widget.controller;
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
              padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const SizedBox(height: 4),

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
                                decoration: BoxDecoration(color: statusColor, shape: BoxShape.circle),
                              ),
                              const SizedBox(width: 6),
                              Flexible(
                                child: Text(
                                  session.status.displayName,
                                  style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: statusColor),
                                  overflow: TextOverflow.ellipsis,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 4),

                  // Transport Mode Pill
                  Center(
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 2),
                      decoration: BoxDecoration(
                        color: AppColors.raisedSurface,
                        borderRadius: BorderRadius.circular(6),
                      ),
                      child: Text(
                        session.callType.displayName,
                        style: const TextStyle(fontSize: 11, color: AppColors.textMuted, fontWeight: FontWeight.w500),
                      ),
                    ),
                  ),
                  const SizedBox(height: 12),

                  // Counterpart & Call Timer
                  Center(
                    child: Column(
                      children: [
                        Container(
                          width: 60,
                          height: 60,
                          decoration: BoxDecoration(
                            color: AppColors.raisedSurface,
                            shape: BoxShape.circle,
                            border: Border.all(color: statusColor, width: 2),
                          ),
                          child: Icon(
                            session.callType == CallType.internet ? Icons.wifi_calling_3 : Icons.person_outline,
                            size: 30,
                            color: AppColors.textPrimary,
                          ),
                        ),
                        const SizedBox(height: 10),
                        Text(
                          session.counterpartNumber.isNotEmpty ? session.counterpartNumber : 'Unknown Counterpart',
                          style: const TextStyle(
                            fontSize: 22,
                            fontWeight: FontWeight.bold,
                            color: AppColors.textPrimary,
                            letterSpacing: 0.4,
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
                  const SizedBox(height: 16),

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

                  // Live Captions Area
                  Card(
                    child: Container(
                      constraints: const BoxConstraints(minHeight: 96),
                      padding: const EdgeInsets.all(14),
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
                          if (controller.captions.isNotEmpty)
                            Container(
                              constraints: const BoxConstraints(maxHeight: 180),
                              child: ListView.builder(
                                shrinkWrap: true,
                                reverse: true,
                                itemCount: controller.captions.length,
                                itemBuilder: (ctx, idx) {
                                  final caption = controller.captions[controller.captions.length - 1 - idx];
                                  final isMe = caption.isCallerSpeaking;
                                  return Container(
                                    margin: const EdgeInsets.only(bottom: 10),
                                    padding: const EdgeInsets.all(10),
                                    decoration: BoxDecoration(
                                      color: isMe
                                          ? AppColors.primary.withAlpha(25)
                                          : AppColors.raisedSurface,
                                      borderRadius: BorderRadius.circular(10),
                                      border: Border.all(
                                        color: isMe
                                            ? AppColors.primary.withAlpha(75)
                                            : AppColors.border,
                                      ),
                                    ),
                                    child: Column(
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: [
                                        Row(
                                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                          children: [
                                            Text(
                                              isMe ? 'You Spoke' : 'Counterpart Spoke',
                                              style: TextStyle(
                                                fontSize: 11,
                                                fontWeight: FontWeight.w600,
                                                color: isMe ? AppColors.primary : AppColors.translationActive,
                                              ),
                                            ),
                                            if (!caption.isFinal)
                                              const Text(
                                                'transcribing...',
                                                style: TextStyle(fontSize: 10, color: AppColors.textMuted, fontStyle: FontStyle.italic),
                                              ),
                                          ],
                                        ),
                                        const SizedBox(height: 4),
                                        Text(
                                          caption.sourceText,
                                          style: const TextStyle(fontSize: 14, color: AppColors.textPrimary),
                                        ),
                                        if (caption.translatedText.isNotEmpty) ...[
                                          const SizedBox(height: 4),
                                          Text(
                                            caption.translatedText,
                                            style: const TextStyle(
                                              fontSize: 14,
                                              fontWeight: FontWeight.w500,
                                              color: AppColors.translationActive,
                                            ),
                                          ),
                                        ],
                                      ],
                                    ),
                                  );
                                },
                              ),
                            )
                          else
                            Center(
                              child: Padding(
                                padding: const EdgeInsets.symmetric(horizontal: 16),
                                child: Text(
                                  controller.isTranslated
                                      ? 'AI translation active. Live spoken turns appear here via encrypted room data channel without server storage.'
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
                        onPressed: session.isPendingOperation ? null : _onPauseTranslationPressed,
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
                        onPressed: (!isConnected || session.isPendingOperation) ? null : _onStartTranslationPressed,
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
                          label: controller.liveKitService == null
                              ? 'Mute (Pending)'
                              : (controller.isMicrophoneMuted ? 'Muted' : 'Mute'),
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
                          label: controller.liveKitService == null
                              ? 'Speaker (Pending)'
                              : (controller.isSpeakerphoneOn ? 'Speaker' : 'Earpiece'),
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
                      const SizedBox(width: 8),
                      Expanded(
                        child: _AudioButton(
                          icon: Icons.location_on_outlined,
                          label: 'Location',
                          isPending: false,
                          unavailableReason: 'Open Google Maps to share your location',
                          onPressed: _onShareLocationPressed,
                        ),
                      ),
                    ],
                  ),
                  if (controller.isReconnecting) ...[
                    const SizedBox(height: 10),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                      decoration: BoxDecoration(
                        color: AppColors.warning.withValues(alpha: 0.14),
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(color: AppColors.warning.withValues(alpha: 0.5)),
                      ),
                      child: const Row(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          SizedBox(
                            width: 14,
                            height: 14,
                            child: CircularProgressIndicator(strokeWidth: 2, color: AppColors.warning),
                          ),
                          SizedBox(width: 8),
                          Text(
                            'Reconnecting audio...',
                            style: TextStyle(color: AppColors.warning, fontSize: 12),
                          ),
                        ],
                      ),
                    ),
                  ],
                  const SizedBox(height: 16),

                  // Primary End Call / Dismiss Action
                  if (isTerminated)
                    OutlinedButton(
                      onPressed: widget.onReturnHome ?? () => Navigator.of(context).maybePop(),
                      style: OutlinedButton.styleFrom(
                        minimumSize: const Size(double.infinity, 50),
                        side: const BorderSide(color: AppColors.border),
                      ),
                      child: const Text('Return to Call Home'),
                    )
                  else
                    ElevatedButton.icon(
                      onPressed: session.status == CallStatus.ending ? null : _onEndCallPressed,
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
    return Tooltip(
      message: unavailableReason,
      child: Opacity(
        opacity: isPending ? 0.55 : 1.0,
        child: InkWell(
          onTap: onPressed,
          borderRadius: BorderRadius.circular(16),
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
            decoration: BoxDecoration(
              color: AppColors.surface,
              borderRadius: BorderRadius.circular(16),
              border: Border.all(color: AppColors.border),
            ),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(icon, color: AppColors.textPrimary, size: 24),
                const SizedBox(height: 6),
                Text(label, style: const TextStyle(fontSize: 12, color: AppColors.textMuted)),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
