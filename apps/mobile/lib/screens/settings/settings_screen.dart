import 'package:flutter/material.dart';
import '../../app/app_theme.dart';
import '../../services/permission_service.dart';
import '../../widgets/preferences_scope.dart';

/// Settings screen for configuring languages, inspecting permissions,
/// and reviewing privacy disclosures.
class SettingsScreen extends StatefulWidget {
  final PermissionService permissionService;

  const SettingsScreen({
    super.key,
    this.permissionService = const DevicePermissionService(),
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
                  children: const [
                    Row(
                      children: [
                        Icon(Icons.shield_outlined, color: AppColors.translationActive, size: 20),
                        SizedBox(width: 10),
                        Text('Privacy-First Design', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600)),
                      ],
                    ),
                    SizedBox(height: 8),
                    Text(
                      '• Zero Audio Retention: Call audio is processed in memory and discarded.\n• Local Storage Only: Transcripts remain strictly on your Android device.\n• Consent Disclosure: Counterpart receives an audible AI notice before translation starts.',
                      style: TextStyle(fontSize: 12, color: AppColors.textMuted, height: 1.5),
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
