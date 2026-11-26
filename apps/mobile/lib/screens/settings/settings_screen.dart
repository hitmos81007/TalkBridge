import 'package:flutter/material.dart';
import '../../app/app_theme.dart';
import '../../controllers/device_controller.dart';
import '../../services/permission_service.dart';
import '../../widgets/device_scope.dart';
import '../../widgets/preferences_scope.dart';

/// Settings screen for configuring languages, inspecting permissions,
/// registering device identity, and reviewing privacy disclosures.
class SettingsScreen extends StatefulWidget {
  final PermissionService permissionService;
  final DeviceController? deviceController;

  const SettingsScreen({
    super.key,
    this.permissionService = const DevicePermissionService(),
    this.deviceController,
  });

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  AppPermissionStatus _micStatus = AppPermissionStatus.denied;
  AppPermissionStatus _notifStatus = AppPermissionStatus.denied;
  bool _isLoading = true;

  @override
  void initState() {
    super.initState();
    _checkPermissions();
  }

  Future<void> _checkPermissions() async {
    final mic = await widget.permissionService.checkMicrophonePermission();
    final notif = await widget.permissionService.checkNotificationPermission();
    if (mounted) {
      setState(() {
        _micStatus = mic;
        _notifStatus = notif;
        _isLoading = false;
      });
    }
  }

  Future<void> _requestMic() async {
    final status = await widget.permissionService.requestMicrophonePermission();
    if (mounted) {
      setState(() => _micStatus = status);
    }
  }

  Future<void> _requestNotif() async {
    final status = await widget.permissionService.requestNotificationPermission();
    if (mounted) {
      setState(() => _notifStatus = status);
    }
  }

  String _formatStatus(AppPermissionStatus status) {
    switch (status) {
      case AppPermissionStatus.granted:
        return 'Granted';
      case AppPermissionStatus.denied:
        return 'Not Granted';
      case AppPermissionStatus.permanentlyDenied:
        return 'Blocked (Open Settings)';
      case AppPermissionStatus.restricted:
        return 'Restricted';
      case AppPermissionStatus.unsupported:
        return 'Unsupported';
    }
  }

  Color _statusColor(AppPermissionStatus status) {
    switch (status) {
      case AppPermissionStatus.granted:
        return AppColors.translationActive;
      case AppPermissionStatus.denied:
        return AppColors.warning;
      case AppPermissionStatus.permanentlyDenied:
      case AppPermissionStatus.restricted:
        return AppColors.danger;
      case AppPermissionStatus.unsupported:
        return AppColors.textMuted;
    }
  }

  @override
  Widget build(BuildContext context) {
    final prefs = PreferencesScope.of(context);
    final device = widget.deviceController ?? DeviceScope.maybeOf(context);

    return Scaffold(
      appBar: AppBar(
        title: const Text('Settings'),
      ),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 16),
          children: [
            // Section: Language Pair
            const Text(
              'LANGUAGE PREFERENCES',
              style: TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w600,
                color: AppColors.textMuted,
                letterSpacing: 1.1,
              ),
            ),
            const SizedBox(height: 10),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        const Text(
                          'My Spoken Language',
                          style: TextStyle(fontSize: 14, color: AppColors.textPrimary),
                        ),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                          decoration: BoxDecoration(
                            color: AppColors.raisedSurface,
                            borderRadius: BorderRadius.circular(8),
                          ),
                          child: Text(
                            prefs.myLanguageInfo.displayName,
                            style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: AppColors.primary),
                          ),
                        ),
                      ],
                    ),
                    const Divider(height: 24),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        const Text(
                          'Other Person Speaks',
                          style: TextStyle(fontSize: 14, color: AppColors.textPrimary),
                        ),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                          decoration: BoxDecoration(
                            color: AppColors.raisedSurface,
                            borderRadius: BorderRadius.circular(8),
                          ),
                          child: Text(
                            prefs.otherLanguageInfo.displayName,
                            style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: AppColors.translationActive),
                          ),
                        ),
                      ],
                    ),
                    const Divider(height: 24),
                    SizedBox(
                      width: double.infinity,
                      child: OutlinedButton.icon(
                        onPressed: () => prefs.swapLanguages(),
                        icon: const Icon(Icons.swap_vert, size: 18),
                        label: const Text('Swap Languages'),
                        style: OutlinedButton.styleFrom(
                          side: const BorderSide(color: AppColors.border),
                          foregroundColor: AppColors.translationActive,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 8),
            const Padding(
              padding: EdgeInsets.symmetric(horizontal: 4),
              child: Text(
                'v1 prototype is configured for bidirectional Tamil ↔ Telugu translation.',
                style: TextStyle(fontSize: 12, color: AppColors.textMuted),
              ),
            ),
            const SizedBox(height: 24),

            // Section: Android Permissions
            const Text(
              'DEVICE PERMISSIONS',
              style: TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w600,
                color: AppColors.textMuted,
                letterSpacing: 1.1,
              ),
            ),
            const SizedBox(height: 10),
            Card(
              child: Column(
                children: [
                  ListTile(
                    leading: const Icon(Icons.mic, color: AppColors.textPrimary),
                    title: const Text('Microphone', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w500)),
                    subtitle: Text(
                      _isLoading ? 'Checking...' : _formatStatus(_micStatus),
                      style: TextStyle(fontSize: 12, color: _statusColor(_micStatus)),
                    ),
                    trailing: _micStatus == AppPermissionStatus.granted
                        ? const Icon(Icons.check_circle, color: AppColors.translationActive, size: 20)
                        : TextButton(
                            onPressed: _requestMic,
                            child: const Text('Request', style: TextStyle(fontSize: 13)),
                          ),
                  ),
                  const Divider(height: 1),
                  ListTile(
                    leading: const Icon(Icons.notifications, color: AppColors.textPrimary),
                    title: const Text('Notifications', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w500)),
                    subtitle: Text(
                      _isLoading ? 'Checking...' : _formatStatus(_notifStatus),
                      style: TextStyle(fontSize: 12, color: _statusColor(_notifStatus)),
                    ),
                    trailing: _notifStatus == AppPermissionStatus.granted
                        ? const Icon(Icons.check_circle, color: AppColors.translationActive, size: 20)
                        : TextButton(
                            onPressed: _requestNotif,
                            child: const Text('Request', style: TextStyle(fontSize: 13)),
                          ),
                  ),
                  const Divider(height: 1),
                  ListTile(
                    leading: const Icon(Icons.settings, color: AppColors.textMuted),
                    title: const Text('App System Settings', style: TextStyle(fontSize: 14)),
                    trailing: const Icon(Icons.arrow_forward_ios, size: 14, color: AppColors.textMuted),
                    onTap: () => widget.permissionService.openAppSettings(),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 24),

            // Section: Device & Network Identity (Hour 16)
            if (device != null) ...[
              const Text(
                'DEVICE & NETWORK IDENTITY',
                style: TextStyle(
                  fontSize: 12,
                  fontWeight: FontWeight.w600,
                  color: AppColors.textMuted,
                  letterSpacing: 1.1,
                ),
              ),
              const SizedBox(height: 10),
              _DeviceIdentityCard(controller: device),
              const SizedBox(height: 24),
            ],

            // Section: Privacy & Ethics
            const Text(
              'PRIVACY & SECURITY',
              style: TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w600,
                color: AppColors.textMuted,
                letterSpacing: 1.1,
              ),
            ),
            const SizedBox(height: 10),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Row(
                      children: [
                        Icon(Icons.shield_outlined, color: AppColors.translationActive, size: 20),
                        SizedBox(width: 10),
                        Text('Privacy-First Design', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600)),
                      ],
                    ),
                    const SizedBox(height: 8),
                    const Text(
                      '• Zero Audio Retention: Call audio is processed in memory and discarded.\n• Consent Disclosure: Counterpart receives an audible AI notice before translation starts.',
                      style: TextStyle(fontSize: 12, color: AppColors.textMuted, height: 1.5),
                    ),
                    const Divider(height: 24),
                    // Transcript local-save opt-in (CP7B).
                    Row(
                      children: [
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: const [
                              Text(
                                'Save call transcripts locally',
                                style: TextStyle(fontSize: 14, color: AppColors.textPrimary),
                              ),
                              SizedBox(height: 2),
                              Text(
                                'Transcripts are stored only on this device (unencrypted SQLite; cloud backup disabled). Never uploaded.',
                                style: TextStyle(fontSize: 12, color: AppColors.textMuted, height: 1.4),
                              ),
                            ],
                          ),
                        ),
                        Switch(
                          value: prefs.saveLocalTranscripts,
                          activeColor: AppColors.translationActive,
                          onChanged: (value) => prefs.updateSaveLocalTranscripts(value),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 24),

            // App Version
            Center(
              child: Text(
                'TalkBridge v1.0-prototype (Build 1)\nHour 9 App Shell',
                textAlign: TextAlign.center,
                style: const TextStyle(fontSize: 12, color: AppColors.textMuted, height: 1.4),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _DeviceIdentityCard extends StatelessWidget {
  final DeviceController controller;

  const _DeviceIdentityCard({required this.controller});

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: controller,
      builder: (context, _) {
        final identity = controller.identity;
        final isRegistered = controller.isRegistered;
        final statusColor = isRegistered ? AppColors.translationActive : AppColors.warning;

        return Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // Header with status badge
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text(
                      'App Installation ID',
                      style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: AppColors.textPrimary),
                    ),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                      decoration: BoxDecoration(
                        color: statusColor.withAlpha(38),
                        borderRadius: BorderRadius.circular(8),
                        border: Border.all(color: statusColor),
                      ),
                      child: Text(
                        identity?.statusLabel ?? 'Local Only (Unregistered)',
                        style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: statusColor),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 8),

                // Installation UUID Display
                SelectableText(
                  identity?.installationId ?? 'Generating identity...',
                  style: const TextStyle(
                    fontSize: 12,
                    fontFamily: 'monospace',
                    color: AppColors.textPrimary,
                  ),
                ),
                const SizedBox(height: 4),
                const Text(
                  'Anonymous installation UUID v4 — no hardware fingerprinting.',
                  style: TextStyle(fontSize: 11, color: AppColors.textMuted),
                ),

                // Registered Details
                if (isRegistered) ...[
                  const Divider(height: 24),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const Text('Backend Device ID', style: TextStyle(fontSize: 13, color: AppColors.textMuted)),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          identity?.deviceId != null
                              ? (identity!.deviceId!.length > 13
                                  ? '${identity.deviceId!.substring(0, 13)}...'
                                  : identity.deviceId!)
                              : 'Unknown',
                          textAlign: TextAlign.end,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(fontSize: 13, fontFamily: 'monospace', color: AppColors.textPrimary),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const Text('Assigned Bridge DID', style: TextStyle(fontSize: 13, color: AppColors.textMuted)),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          identity?.assignedDid ?? 'TalkBridge bridge number — pending allocation',
                          textAlign: TextAlign.end,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(fontSize: 13, color: AppColors.translationActive),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const Text('Shareable Invite Code', style: TextStyle(fontSize: 13, color: AppColors.textMuted)),
                      const SizedBox(width: 8),
                      Flexible(
                        child: Text(
                          identity?.inviteCode ?? 'Pending sync',
                          textAlign: TextAlign.end,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                            fontSize: 13,
                            fontFamily: 'monospace',
                            fontWeight: FontWeight.w600,
                            color: AppColors.primary,
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 6),
                  Align(
                    alignment: Alignment.centerRight,
                    child: TextButton.icon(
                      onPressed: controller.isLoading ? null : () => controller.rotateInviteCode(),
                      icon: const Icon(Icons.refresh, size: 15),
                      label: const Text('Rotate Invite Code', style: TextStyle(fontSize: 12)),
                      style: TextButton.styleFrom(
                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                        visualDensity: VisualDensity.compact,
                      ),
                    ),
                  ),
                ],

                // Error / Success Feedback
                if (controller.errorMessage != null) ...[
                  const SizedBox(height: 12),
                  Container(
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: AppColors.danger.withAlpha(38),
                      borderRadius: BorderRadius.circular(8),
                      border: Border.all(color: AppColors.danger),
                    ),
                    child: Row(
                      children: [
                        const Icon(Icons.error_outline, size: 18, color: AppColors.danger),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            controller.errorMessage!,
                            style: const TextStyle(fontSize: 12, color: AppColors.textPrimary),
                          ),
                        ),
                      ],
                    ),
                  ),
                ] else if (controller.successMessage != null) ...[
                  const SizedBox(height: 12),
                  Container(
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: AppColors.translationActive.withAlpha(38),
                      borderRadius: BorderRadius.circular(8),
                      border: Border.all(color: AppColors.translationActive),
                    ),
                    child: Row(
                      children: [
                        const Icon(Icons.check_circle_outline, size: 18, color: AppColors.translationActive),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            controller.successMessage!,
                            style: const TextStyle(fontSize: 12, color: AppColors.textPrimary),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],

                const Divider(height: 24),

                // Action button
                SizedBox(
                  width: double.infinity,
                  child: controller.isLoading
                      ? const Center(
                          child: Padding(
                            padding: EdgeInsets.symmetric(vertical: 8),
                            child: SizedBox(
                              width: 24,
                              height: 24,
                              child: CircularProgressIndicator(strokeWidth: 2),
                            ),
                          ),
                        )
                      : ElevatedButton.icon(
                          onPressed: () => controller.registerDevice(),
                          icon: Icon(isRegistered ? Icons.sync : Icons.cloud_upload_outlined, size: 18),
                          label: Text(isRegistered ? 'Sync Device Profile' : 'Register with TalkBridge'),
                          style: ElevatedButton.styleFrom(
                            backgroundColor: isRegistered ? AppColors.surface : AppColors.primary,
                            foregroundColor: isRegistered ? AppColors.textPrimary : Colors.white,
                            side: isRegistered ? const BorderSide(color: AppColors.border) : null,
                          ),
                        ),
                ),
              ],
            ),
          ),
        );
      },
    );
  }
}
