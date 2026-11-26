import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../../app/app_theme.dart';
import '../../controllers/call_controller.dart';
import '../../controllers/call_signalling_controller.dart';
import '../../controllers/preferences_controller.dart';
import '../../models/call_state.dart';
import '../../services/call_service.dart';
import '../../utils/phone_number_validator.dart';
import '../../widgets/device_scope.dart';
import '../../widgets/dialpad.dart';
import '../../widgets/preferences_scope.dart';
import 'active_call_screen.dart';

/// Unified Call Home Screen supporting BOTH calling modes:
/// - Mode A: Internet Call (App-to-App via secure shareable TB-XXXX-XXXX invite code)
/// - Mode B: Regular Number Call (App-to-Telephone via Exotel/LiveKit SIP gateway)
class CallHomeScreen extends StatefulWidget {
  final CallService? callService;
  final CallController? callController;
  final CallSignallingController? signallingController;

  const CallHomeScreen({
    super.key,
    this.callService,
    this.callController,
    this.signallingController,
  });

  @override
  State<CallHomeScreen> createState() => _CallHomeScreenState();
}

class _CallHomeScreenState extends State<CallHomeScreen> {
  final TextEditingController _phoneController = TextEditingController();
  final TextEditingController _inviteCodeController = TextEditingController();

  CallType _selectedMode = CallType.regularNumber;
  PhoneNumberValidationResult? _validationResult;
  String? _internetError;
  bool _hasAttemptedCall = false;
  bool _showDialpad = false;
  bool _isBusy = false;
  StreamSubscription<CallNotificationAction>? _notifActionSub;

  @override
  void initState() {
    super.initState();
    _phoneController.addListener(_onPhoneChanged);
    _notifActionSub = widget.signallingController?.onNotificationAction.listen(_handleNotificationAction);
  }

  Future<void> _handleNotificationAction(CallNotificationAction event) async {
    if (!mounted || _isBusy) return;
    final sig = widget.signallingController;
    if (sig == null) return;
    await sig.refreshPendingInvitations();
    if (!mounted) return;

    if (event.callType == 'internet') {
      final inv = sig.incomingInvitations.where((i) =>
          (event.invitationId.isNotEmpty && i.id == event.invitationId) ||
          i.callSessionId == event.callId).firstOrNull;
      if (inv == null) return;
      if (event.action == 'answer') {
        await _onAcceptIncomingInvitation(inv);
      } else if (event.action == 'decline') {
        await _onDeclineIncomingInvitation(inv);
      }
      return;
    }

    final pstn = sig.incomingPstnCalls.where((s) => s.id == event.callId).firstOrNull;
    if (pstn == null) return;
    if (event.action == 'answer') {
      await _onAcceptIncomingPstnCall(pstn);
    } else if (event.action == 'decline') {
      await _onDeclineIncomingPstnCall(pstn);
    }
  }

  @override
  void dispose() {
    _notifActionSub?.cancel();
    _phoneController.removeListener(_onPhoneChanged);
    _phoneController.dispose();
    _inviteCodeController.dispose();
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

  void _openActiveCallScreen() {
    final ctrl = widget.callController;
    if (ctrl == null || !mounted) return;
    Navigator.of(context).push(
      MaterialPageRoute(
        builder: (ctx) => ActiveCallScreen(
          controller: ctrl,
          callService: widget.callService,
          onReturnHome: () {
            ctrl.reset();
            Navigator.of(ctx).pop();
          },
        ),
      ),
    );
  }

  Future<void> _onRegularCallPressed(PreferencesController prefs) async {
    final result = PhoneNumberValidator.validate(_phoneController.text);
    setState(() {
      _hasAttemptedCall = true;
      _validationResult = result;
    });

    if (!result.isValid) {
      return;
    }

    final formatted = result.formattedDisplay ?? result.rawInput ?? '';
    final e164 = result.normalizedE164 ?? '';
    final svc = widget.callService;
    final deviceCtrl = DeviceScope.maybeOf(context);
    final isRegistered = deviceCtrl?.isRegistered ?? false;

    // Try real backend call initiation ONLY when device is registered and a live CallService is configured.
    if (svc != null && svc is! UnavailableCallService && isRegistered) {
      setState(() => _isBusy = true);
      try {
        await svc.startOutgoingCall(
          destinationE164: e164,
          myLanguage: prefs.myLanguage,
          otherLanguage: prefs.otherLanguage,
        );
        if (mounted) {
          _openActiveCallScreen();
        }
        return;
      } on CallServiceException catch (e) {
        if (!mounted) return;
        _showTelephonyUnavailableDialog(formatted: formatted, e164: e164, detail: e.message);
        return;
      } catch (e) {
        if (!mounted) return;
        _showTelephonyUnavailableDialog(formatted: formatted, e164: e164, detail: '$e');
        return;
      } finally {
        if (mounted) setState(() => _isBusy = false);
      }
    }

    _showTelephonyUnavailableDialog(formatted: formatted, e164: e164);
  }

  void _showTelephonyUnavailableDialog({
    required String formatted,
    required String e164,
    String? detail,
  }) {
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
            Text(
              detail ??
                  'Live phone call connectivity requires LiveKit Cloud and Exotel SIP trunk integration, scheduled for Phases 3 to 5.\n\nTalkBridge does not simulate fake telephone calls.',
              style: const TextStyle(color: AppColors.textMuted, fontSize: 14, height: 1.5),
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

  Future<void> _onStartInternetCall(PreferencesController prefs) async {
    final code = _inviteCodeController.text.trim().toUpperCase();
    if (code.length < 5) {
      setState(() => _internetError = 'Enter a valid TalkBridge invite code (e.g., TB-XXXX-XXXX).');
      return;
    }
    final deviceCtrl = DeviceScope.maybeOf(context);
    if (deviceCtrl != null && !deviceCtrl.isRegistered) {
      setState(() => _internetError = 'Please register your device first to place an Internet Call.');
      return;
    }
    final svc = widget.callService;
    final ctrl = widget.callController;
    if (svc == null || svc is UnavailableCallService || ctrl == null) {
      setState(() => _internetError = 'Backend service is unavailable.');
      return;
    }

    setState(() {
      _internetError = null;
      _isBusy = true;
    });

    try {
      final result = await svc.createInternetInvitation(
        recipientInviteCode: code,
        myLanguage: prefs.myLanguage,
        otherLanguage: prefs.otherLanguage,
      );
      ctrl.startInternetOutgoingCall(
        invitationId: result.invitation.id,
        callId: result.session.id,
        peerLabel: 'Peer ($code)',
        myLanguage: prefs.myLanguage,
        otherLanguage: prefs.otherLanguage,
        serverUrl: result.appRoomToken?.serverUrl,
        roomToken: result.appRoomToken?.token,
      );
      if (mounted) {
        _openActiveCallScreen();
      }
    } on CallServiceException catch (e) {
      setState(() => _internetError = e.message);
    } catch (e) {
      setState(() => _internetError = 'Failed to create internet call invitation: $e');
    } finally {
      if (mounted) setState(() => _isBusy = false);
    }
  }

  Future<void> _onAcceptIncomingInvitation(CallInvitationDto inv) async {
    final svc = widget.callService;
    final ctrl = widget.callController;
    final sig = widget.signallingController;
    if (svc == null || ctrl == null) return;

    setState(() => _isBusy = true);
    try {
      final accepted = await svc.acceptInternetInvitation(inv.id);
      sig?.clearInvitation(inv.id);
      ctrl.onIncomingInternetCall(
        invitationId: inv.id,
        callId: accepted.session.id,
        callerLabel: inv.callerDisplayName ?? 'TalkBridge Peer',
        myLanguage: accepted.session.otherLanguage,
        otherLanguage: accepted.session.myLanguage,
      );
      ctrl.acceptIncomingCall();
      ctrl.onRoomTokenIssued(
        serverUrl: accepted.peerRoomToken.serverUrl,
        roomToken: accepted.peerRoomToken.token,
      );
      if (mounted) {
        _openActiveCallScreen();
      }
    } on CallServiceException catch (e) {
      sig?.clearInvitation(inv.id);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(e.message), backgroundColor: AppColors.danger),
        );
      }
    } finally {
      if (mounted) setState(() => _isBusy = false);
    }
  }

  Future<void> _onDeclineIncomingInvitation(CallInvitationDto inv) async {
    final svc = widget.callService;
    final sig = widget.signallingController;
    if (svc == null) return;
    try {
      await svc.declineInternetInvitation(inv.id);
    } catch (_) {}
    sig?.clearInvitation(inv.id);
  }

  Future<void> _onAcceptIncomingPstnCall(BackendCallSessionDto sess) async {
    final svc = widget.callService;
    final ctrl = widget.callController;
    final sig = widget.signallingController;
    if (svc == null || ctrl == null) return;

    setState(() => _isBusy = true);
    try {
      ctrl.onIncomingCall(
        callId: sess.id,
        callerNumber: sess.calleeE164 ?? 'Regular Phone Caller',
        myLanguage: sess.myLanguage,
        otherLanguage: sess.otherLanguage,
      );
      final accepted = await svc.acceptIncomingPstnCall(sess.id);
      sig?.clearPstnCall(sess.id);
      if (accepted.appRoomToken != null) {
        ctrl.onRoomTokenIssued(
          serverUrl: accepted.appRoomToken!.serverUrl,
          roomToken: accepted.appRoomToken!.token,
        );
      }
      ctrl.syncFromBackend(
        backendStatus: accepted.session.status,
        mode: accepted.session.mode,
        isWorkerReady: accepted.session.workerStatus == 'ready',
        callerConsented: accepted.session.callerConsented,
        peerConsented: accepted.session.peerConsented,
        endReason: accepted.session.endReason,
      );
      if (mounted) {
        _openActiveCallScreen();
      }
    } on CallServiceException catch (e) {
      sig?.clearPstnCall(sess.id);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(e.message), backgroundColor: AppColors.danger),
        );
      }
    } finally {
      if (mounted) setState(() => _isBusy = false);
    }
  }

  Future<void> _onDeclineIncomingPstnCall(BackendCallSessionDto sess) async {
    final svc = widget.callService;
    final sig = widget.signallingController;
    if (svc == null) return;
    try {
      await svc.rejectIncomingCall(sess.id);
    } catch (_) {}
    sig?.clearPstnCall(sess.id);
  }

  @override
  Widget build(BuildContext context) {
    final prefs = PreferencesScope.of(context);
    final device = DeviceScope.maybeOf(context);
    final sig = widget.signallingController;
    final isInvalid = _hasAttemptedCall && (_validationResult == null || !_validationResult!.isValid);
    final isValid = _validationResult != null && _validationResult!.isValid;

    return Scaffold(
      appBar: AppBar(title: const Text('TalkBridge')),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              // Live Incoming Call Alert Banners (Mode A Internet + Mode B Regular Number DID)
              if (sig != null)
                ListenableBuilder(
                  listenable: sig,
                  builder: (context, _) {
                    final incoming = sig.latestIncomingInvitation;
                    final incomingPstn = sig.latestIncomingPstnCall;
                    if (incoming == null && incomingPstn == null) return const SizedBox.shrink();
                    return Column(
                      children: [
                        if (incoming != null)
                          Card(
                            margin: const EdgeInsets.only(bottom: 16),
                            color: AppColors.raisedSurface,
                            shape: RoundedRectangleBorder(
                              borderRadius: BorderRadius.circular(14),
                              side: const BorderSide(color: AppColors.translationActive, width: 1.5),
                            ),
                            child: Padding(
                              padding: const EdgeInsets.all(14),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Row(
                                    children: [
                                      const Icon(Icons.ring_volume, color: AppColors.translationActive, size: 20),
                                      const SizedBox(width: 8),
                                      Expanded(
                                        child: Text(
                                          'Incoming Internet Call from ${incoming.callerDisplayName ?? "TalkBridge User"}',
                                          style: const TextStyle(
                                            fontSize: 14,
                                            fontWeight: FontWeight.bold,
                                            color: AppColors.textPrimary,
                                          ),
                                        ),
                                      ),
                                    ],
                                  ),
                                  const SizedBox(height: 6),
                                  Text(
                                    'Languages: ${incoming.callerOtherLanguage} ↔ ${incoming.callerMyLanguage}',
                                    style: const TextStyle(fontSize: 12, color: AppColors.textMuted),
                                  ),
                                  const SizedBox(height: 12),
                                  Row(
                                    children: [
                                      Expanded(
                                        child: OutlinedButton.icon(
                                          onPressed: _isBusy ? null : () => _onDeclineIncomingInvitation(incoming),
                                          icon: const Icon(Icons.call_end, size: 16, color: AppColors.danger),
                                          label: const Text('Decline', style: TextStyle(color: AppColors.danger)),
                                        ),
                                      ),
                                      const SizedBox(width: 10),
                                      Expanded(
                                        child: ElevatedButton.icon(
                                          onPressed: _isBusy ? null : () => _onAcceptIncomingInvitation(incoming),
                                          icon: const Icon(Icons.call, size: 16),
                                          label: const Text('Accept'),
                                          style: ElevatedButton.styleFrom(
                                            backgroundColor: AppColors.translationActive,
                                            foregroundColor: Colors.black,
                                          ),
                                        ),
                                      ),
                                    ],
                                  ),
                                ],
                              ),
                            ),
                          ),
                        if (incomingPstn != null)
                          Card(
                            margin: const EdgeInsets.only(bottom: 16),
                            color: AppColors.raisedSurface,
                            shape: RoundedRectangleBorder(
                              borderRadius: BorderRadius.circular(14),
                              side: const BorderSide(color: AppColors.primary, width: 1.5),
                            ),
                            child: Padding(
                              padding: const EdgeInsets.all(14),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Row(
                                    children: [
                                      const Icon(Icons.phone_in_talk, color: AppColors.primary, size: 20),
                                      const SizedBox(width: 8),
                                      Expanded(
                                        child: Text(
                                          'Incoming Regular Number Call (${incomingPstn.calleeE164 ?? "PSTN Caller"})',
                                          style: const TextStyle(
                                            fontSize: 14,
                                            fontWeight: FontWeight.bold,
                                            color: AppColors.textPrimary,
                                          ),
                                        ),
                                      ),
                                    ],
                                  ),
                                  const SizedBox(height: 6),
                                  Text(
                                    'Bridge Languages: ${incomingPstn.myLanguage} ↔ ${incomingPstn.otherLanguage}',
                                    style: const TextStyle(fontSize: 12, color: AppColors.textMuted),
                                  ),
                                  const SizedBox(height: 12),
                                  Row(
                                    children: [
                                      Expanded(
                                        child: OutlinedButton.icon(
                                          onPressed: _isBusy ? null : () => _onDeclineIncomingPstnCall(incomingPstn),
                                          icon: const Icon(Icons.call_end, size: 16, color: AppColors.danger),
                                          label: const Text('Decline', style: TextStyle(color: AppColors.danger)),
                                        ),
                                      ),
                                      const SizedBox(width: 10),
                                      Expanded(
                                        child: ElevatedButton.icon(
                                          onPressed: _isBusy ? null : () => _onAcceptIncomingPstnCall(incomingPstn),
                                          icon: const Icon(Icons.call, size: 16),
                                          label: const Text('Accept'),
                                          style: ElevatedButton.styleFrom(
                                            backgroundColor: AppColors.primary,
                                            foregroundColor: Colors.white,
                                          ),
                                        ),
                                      ),
                                    ],
                                  ),
                                ],
                              ),
                            ),
                          ),
                      ],
                    );
                  },
                ),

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
                'Real-time voice translation between Tamil and Telugu across both Internet Calls and ordinary phone calls.',
                style: TextStyle(fontSize: 14, color: AppColors.textMuted, height: 1.4),
              ),
              const SizedBox(height: 20),

              // Dual Calling Mode Selector (Mode A vs Mode B)
              SegmentedButton<CallType>(
                segments: const [
                  ButtonSegment<CallType>(
                    value: CallType.regularNumber,
                    icon: Icon(Icons.phone_outlined, size: 18),
                    label: Text('Regular Number'),
                  ),
                  ButtonSegment<CallType>(
                    value: CallType.internet,
                    icon: Icon(Icons.wifi_calling_3, size: 18),
                    label: Text('Internet Call'),
                  ),
                ],
                selected: {_selectedMode},
                onSelectionChanged: (selection) {
                  setState(() {
                    _selectedMode = selection.first;
                    _internetError = null;
                  });
                },
              ),
              const SizedBox(height: 20),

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
                            const Text('My Language', style: TextStyle(fontSize: 12, color: AppColors.textMuted)),
                            const SizedBox(height: 4),
                            Row(
                              children: [
                                Container(
                                  width: 8,
                                  height: 8,
                                  decoration: const BoxDecoration(color: AppColors.primary, shape: BoxShape.circle),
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
                            child: const Icon(Icons.swap_horiz, color: AppColors.translationActive, size: 20),
                          ),
                        ),
                      ),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.end,
                          children: [
                            const Text('Other Person', style: TextStyle(fontSize: 12, color: AppColors.textMuted)),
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

              if (_selectedMode == CallType.internet) ...[
                // MODE A: INTERNET CALL PANEL
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(14),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text(
                          'MY SHAREABLE INVITE CODE',
                          style: TextStyle(
                            fontSize: 11,
                            fontWeight: FontWeight.w600,
                            color: AppColors.textMuted,
                            letterSpacing: 1.0,
                          ),
                        ),
                        const SizedBox(height: 8),
                        if (device != null)
                          ListenableBuilder(
                            listenable: device,
                            builder: (context, _) {
                              final code = device.identity?.inviteCode;
                              if (!device.isRegistered) {
                                return Row(
                                  children: [
                                    const Expanded(
                                      child: Text(
                                        'Register this device to receive your TalkBridge invite code.',
                                        style: TextStyle(fontSize: 12, color: AppColors.textMuted),
                                      ),
                                    ),
                                    TextButton(
                                      onPressed: device.isLoading ? null : () => device.registerDevice(),
                                      child: const Text('Register'),
                                    ),
                                  ],
                                );
                              }
                              return Row(
                                children: [
                                  Expanded(
                                    child: SelectableText(
                                      code ?? 'Pending sync',
                                      style: const TextStyle(
                                        fontSize: 18,
                                        fontFamily: 'monospace',
                                        fontWeight: FontWeight.bold,
                                        color: AppColors.translationActive,
                                      ),
                                    ),
                                  ),
                                  if (code != null)
                                    IconButton(
                                      tooltip: 'Copy Invite Code',
                                      icon: const Icon(Icons.copy, size: 18, color: AppColors.primary),
                                      onPressed: () {
                                        Clipboard.setData(ClipboardData(text: code));
                                        ScaffoldMessenger.of(context).showSnackBar(
                                          const SnackBar(content: Text('Invite code copied')),
                                        );
                                      },
                                    ),
                                  IconButton(
                                    tooltip: 'Rotate Invite Code',
                                    icon: const Icon(Icons.refresh, size: 18, color: AppColors.textMuted),
                                    onPressed: device.isLoading ? null : () => device.rotateInviteCode(),
                                  ),
                                ],
                              );
                            },
                          ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 16),
                const Text(
                  'Enter Friend Invite Code',
                  style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: AppColors.textPrimary),
                ),
                const SizedBox(height: 8),
                TextField(
                  controller: _inviteCodeController,
                  textCapitalization: TextCapitalization.characters,
                  style: const TextStyle(
                    fontSize: 18,
                    fontFamily: 'monospace',
                    fontWeight: FontWeight.w600,
                    letterSpacing: 1.2,
                    color: AppColors.textPrimary,
                  ),
                  decoration: const InputDecoration(
                    hintText: 'TB-XXXX-XXXX',
                    prefixIcon: Icon(Icons.vpn_key_outlined, color: AppColors.primary),
                  ),
                ),
                if (_internetError != null) ...[
                  const SizedBox(height: 8),
                  Text(
                    _internetError!,
                    style: const TextStyle(color: AppColors.danger, fontSize: 12, fontWeight: FontWeight.w500),
                  ),
                ],
                const SizedBox(height: 16),
                const Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Icon(Icons.verified_user_outlined, color: AppColors.translationActive, size: 16),
                    SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        'Both TalkBridge users talk over internet via isolated rooms without SIM/PSTN charges.',
                        style: TextStyle(fontSize: 12, color: AppColors.textMuted, height: 1.35),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 20),
                ElevatedButton.icon(
                  onPressed: _isBusy ? null : () => _onStartInternetCall(prefs),
                  icon: const Icon(Icons.wifi_calling_3, size: 20),
                  label: Text(_isBusy ? 'Inviting...' : 'Invite & Call (Internet)'),
                ),
              ] else ...[
                // MODE B: REGULAR NUMBER CALL PANEL (Preserves Hour 14 validation & widgets)
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text(
                      'Enter Destination Number',
                      style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: AppColors.textPrimary),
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
                            style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold, color: AppColors.textPrimary),
                          ),
                          const SizedBox(width: 8),
                          Container(width: 1, height: 22, color: AppColors.border),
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

                if (_showDialpad) ...[
                  const SizedBox(height: 16),
                  Dialpad(
                    onDigitPressed: _onDigitPressed,
                    onBackspacePressed: _onBackspacePressed,
                    onClearPressed: _onClearPressed,
                  ),
                ],
                const SizedBox(height: 16),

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
                          'Caller ID: Counterpart will receive a phone call from TalkBridge bridge number — pending allocation, not your personal phone SIM.',
                          style: TextStyle(fontSize: 12, color: AppColors.textMuted, height: 1.35),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 12),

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

                ElevatedButton.icon(
                  onPressed: _isBusy ? null : () => _onRegularCallPressed(prefs),
                  icon: const Icon(Icons.phone_in_talk, size: 20),
                  label: const Text('Call with Translation'),
                ),
                const SizedBox(height: 16),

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
                          'PSTN SIP bridge awaiting Exotel SIP trunk provisioning (use Internet Call mode for instant app-to-app calling)',
                          style: TextStyle(fontSize: 12, color: AppColors.textMuted),
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}
