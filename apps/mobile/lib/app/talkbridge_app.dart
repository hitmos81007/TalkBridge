import 'package:flutter/material.dart';
import 'app_theme.dart';
import '../controllers/call_controller.dart';
import '../controllers/call_signalling_controller.dart';
import '../controllers/device_controller.dart';
import '../controllers/preferences_controller.dart';
import '../db/transcript_database.dart';
import '../screens/call/call_home_screen.dart';
import '../screens/history/history_screen.dart';
import '../screens/onboarding/welcome_screen.dart';
import '../screens/settings/settings_screen.dart';
import '../services/call_service.dart';
import '../services/device_identity_repository.dart';
import '../services/device_registration_service.dart';
import '../services/http_call_service.dart';
import '../services/livekit_service.dart';
import '../services/local_preferences_repository.dart';
import '../services/notification_service.dart';
import '../services/permission_service.dart';
import '../services/secure_credential_store.dart';
import '../widgets/device_scope.dart';
import '../widgets/preferences_scope.dart';

/// Root application widget for TalkBridge.
class TalkBridgeApp extends StatefulWidget {
  final PermissionService permissionService;
  final PreferencesController? preferencesController;
  final DeviceController? deviceController;
  final SecureCredentialStore? secureCredentialStore;
  final CallController? callController;
  final CallService? callService;
  final NotificationService? notificationService;
  final LiveKitConnectionService? liveKitService;
  final bool enableForegroundPolling;

  const TalkBridgeApp({
    super.key,
    this.permissionService = const DevicePermissionService(),
    this.preferencesController,
    this.deviceController,
    this.secureCredentialStore,
    this.callController,
    this.callService,
    this.notificationService,
    this.liveKitService,
    this.enableForegroundPolling = false,
  });

  @override
  State<TalkBridgeApp> createState() => _TalkBridgeAppState();
}

class _TalkBridgeAppState extends State<TalkBridgeApp> {
  late final PreferencesController _controller;
  late final bool _internalController;
  late final DeviceController _deviceController;
  late final bool _internalDeviceController;
  late final LiveKitConnectionService _liveKitService;
  late final bool _internalLiveKitService;
  late final CallController _callController;
  late final bool _internalCallController;
  late final CallService _callService;
  late final NotificationService _notificationService;
  late final bool _internalNotificationService;
  late final CallSignallingController _signallingController;

  @override
  void initState() {
    super.initState();
    if (widget.preferencesController != null) {
      _controller = widget.preferencesController!;
      _internalController = false;
    } else {
      _controller = PreferencesController(
        repository: LocalPreferencesRepository(),
      );
      _internalController = true;
      _controller.load();
    }

    if (widget.deviceController != null) {
      _deviceController = widget.deviceController!;
      _internalDeviceController = false;
    } else {
      _deviceController = DeviceController(
        repository: LocalDeviceIdentityRepository(
          secureStore: widget.secureCredentialStore,
        ),
        registrationService: HttpDeviceRegistrationService(),
      );
      _internalDeviceController = true;
      _deviceController.initialize();
    }

    if (widget.liveKitService != null) {
      _liveKitService = widget.liveKitService!;
      _internalLiveKitService = false;
    } else {
      _liveKitService = DefaultLiveKitConnectionService();
      _internalLiveKitService = true;
    }

    if (widget.callController != null) {
      _callController = widget.callController!;
      _internalCallController = false;
    } else {
      // Wire transcript repo only when user has opted-in via saveLocalTranscripts.
      // The preference is loaded before CallController is built in production;
      // during hot-reload the flag defaults to false (no-op) for safety.
      _callController = CallController(
        liveKitService: _liveKitService,
        permissionService: widget.permissionService,
        transcriptRepository: SqfliteTranscriptRepository(),
        // Opt-in gate: transcripts are saved only when the user has explicitly
        // enabled "Save call transcripts locally" in Settings.
        // The closure captures _controller by reference so it always reads the
        // live value without storing a copy.
        shouldPersistTranscripts: () => _controller.saveLocalTranscripts,
      );
      _internalCallController = true;
    }

    _callService = widget.callService ??
        HttpCallService(
          bearerTokenProvider: () => _deviceController.identity?.deviceToken,
          controller: _callController,
        );

    _callController.onLocalWebRtcConnected = (callId) {
      if (_callController.callType.apiValue == 'internet' &&
          _deviceController.isRegistered &&
          _callService is! UnavailableCallService) {
        _callService.confirmWebRtcConnected(callId).then((dto) {
          _callController.syncFromBackend(
            backendStatus: dto.status,
            mode: dto.mode,
            isWorkerReady: dto.workerStatus == 'ready',
            callerConsented: dto.callerConsented,
            peerConsented: dto.peerConsented,
          );
        }).catchError((_) {});
      }
    };

    if (widget.notificationService != null) {
      _notificationService = widget.notificationService!;
      _internalNotificationService = false;
    } else {
      _notificationService = FirebaseNotificationService();
      _internalNotificationService = true;
    }

    _signallingController = CallSignallingController(
      callService: _callService,
      notificationService: _notificationService,
      deviceController: _deviceController,
      enablePolling: widget.enableForegroundPolling,
    );
    if (widget.enableForegroundPolling || widget.notificationService != null) {
      _signallingController.initialize();
    }
  }

  @override
  void dispose() {
    _signallingController.dispose();
    if (_internalNotificationService) {
      _notificationService.dispose();
    }
    if (_internalCallController) {
      _callController.dispose();
    }
    if (_internalLiveKitService) {
      _liveKitService.dispose();
    }
    if (_internalController) {
      _controller.dispose();
    }
    if (_internalDeviceController) {
      _deviceController.dispose();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return PreferencesScope(
      controller: _controller,
      child: DeviceScope(
        controller: _deviceController,
        child: MaterialApp(
          title: 'TalkBridge',
          debugShowCheckedModeBanner: false,
          theme: AppTheme.darkTheme,
          home: _AppStartupGate(
            controller: _controller,
            permissionService: widget.permissionService,
            callService: _callService,
            callController: _callController,
            signallingController: _signallingController,
          ),
        ),
      ),
    );
  }
}

/// Startup gate that checks onboarding status and manages loading/error states.
class _AppStartupGate extends StatelessWidget {
  final PreferencesController controller;
  final PermissionService permissionService;
  final CallService callService;
  final CallController callController;
  final CallSignallingController signallingController;

  const _AppStartupGate({
    required this.controller,
    required this.permissionService,
    required this.callService,
    required this.callController,
    required this.signallingController,
  });

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: controller,
      builder: (context, _) {
        if (controller.isLoading) {
          return const Scaffold(
            body: Center(
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  Icon(Icons.translate, size: 48, color: AppColors.primary),
                  SizedBox(height: 24),
                  CircularProgressIndicator(color: AppColors.primary),
                  SizedBox(height: 16),
                  Text(
                    'Loading preferences...',
                    style: TextStyle(color: AppColors.textMuted, fontSize: 14),
                  ),
                ],
              ),
            ),
          );
        }

        if (controller.hasError) {
          return Scaffold(
            body: Center(
              child: Padding(
                padding: const EdgeInsets.all(24),
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    const Icon(Icons.error_outline, size: 48, color: AppColors.danger),
                    const SizedBox(height: 16),
                    Text(
                      controller.errorMessage ?? 'An error occurred loading preferences.',
                      textAlign: TextAlign.center,
                      style: const TextStyle(color: AppColors.textPrimary, fontSize: 16),
                    ),
                    const SizedBox(height: 24),
                    ElevatedButton(
                      onPressed: () => controller.load(),
                      child: const Text('Retry'),
                    ),
                  ],
                ),
              ),
            ),
          );
        }

        if (!controller.onboardingCompleted) {
          return const WelcomeScreen();
        }

        return MainNavigationShell(
          permissionService: permissionService,
          callService: callService,
          callController: callController,
          signallingController: signallingController,
        );
      },
    );
  }
}

/// Main navigation shell hosting the 3 core tabs (Call, History, Settings).
class MainNavigationShell extends StatefulWidget {
  final PermissionService permissionService;
  final CallService? callService;
  final CallController? callController;
  final CallSignallingController? signallingController;

  const MainNavigationShell({
    super.key,
    required this.permissionService,
    this.callService,
    this.callController,
    this.signallingController,
  });

  @override
  State<MainNavigationShell> createState() => _MainNavigationShellState();
}

class _MainNavigationShellState extends State<MainNavigationShell> {
  int _currentIndex = 0;

  late final List<Widget> _screens;

  @override
  void initState() {
    super.initState();
    _screens = [
      CallHomeScreen(
        callService: widget.callService,
        callController: widget.callController,
        signallingController: widget.signallingController,
      ),
      HistoryScreen(
        transcriptRepository: widget.callController?.transcriptRepository,
      ),
      SettingsScreen(permissionService: widget.permissionService),
    ];
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: IndexedStack(
        index: _currentIndex,
        children: _screens,
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _currentIndex,
        onDestinationSelected: (index) {
          setState(() => _currentIndex = index);
        },
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.phone_outlined),
            selectedIcon: Icon(Icons.phone),
            label: 'Call',
          ),
          NavigationDestination(
            icon: Icon(Icons.history_outlined),
            selectedIcon: Icon(Icons.history),
            label: 'History',
          ),
          NavigationDestination(
            icon: Icon(Icons.settings_outlined),
            selectedIcon: Icon(Icons.settings),
            label: 'Settings',
          ),
        ],
      ),
    );
  }
}
