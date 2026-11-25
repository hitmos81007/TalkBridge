import 'package:flutter/material.dart';
import 'app_theme.dart';
import '../controllers/device_controller.dart';
import '../controllers/preferences_controller.dart';
import '../screens/call/call_home_screen.dart';
import '../screens/history/history_screen.dart';
import '../screens/onboarding/welcome_screen.dart';
import '../screens/settings/settings_screen.dart';
import '../services/device_identity_repository.dart';
import '../services/device_registration_service.dart';
import '../services/local_preferences_repository.dart';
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

  const TalkBridgeApp({
    super.key,
    this.permissionService = const DevicePermissionService(),
    this.preferencesController,
    this.deviceController,
    this.secureCredentialStore,
  });

  @override
  State<TalkBridgeApp> createState() => _TalkBridgeAppState();
}

class _TalkBridgeAppState extends State<TalkBridgeApp> {
  late final PreferencesController _controller;
  late final bool _internalController;
  late final DeviceController _deviceController;
  late final bool _internalDeviceController;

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
  }

  @override
  void dispose() {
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

  const _AppStartupGate({
    required this.controller,
    required this.permissionService,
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

        // First launch: show Onboarding Welcome Screen
        if (!controller.onboardingCompleted) {
          return const WelcomeScreen();
        }

        // Subsequent launch: bypass onboarding directly to main navigation
        return MainNavigationShell(permissionService: permissionService);
      },
    );
  }
}

/// Main navigation shell hosting the 3 core tabs (Call, History, Settings).
class MainNavigationShell extends StatefulWidget {
  final PermissionService permissionService;

  const MainNavigationShell({
    super.key,
    required this.permissionService,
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
      const CallHomeScreen(),
      const HistoryScreen(),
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
