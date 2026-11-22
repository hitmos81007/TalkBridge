import 'package:flutter/material.dart';
import 'app_theme.dart';
import '../screens/call/call_home_screen.dart';
import '../screens/history/history_screen.dart';
import '../screens/settings/settings_screen.dart';
import '../services/permission_service.dart';

/// Root application widget for TalkBridge.
class TalkBridgeApp extends StatelessWidget {
  final PermissionService permissionService;

  const TalkBridgeApp({
    super.key,
    this.permissionService = const DevicePermissionService(),
  });

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'TalkBridge',
      debugShowCheckedModeBanner: false,
      theme: AppTheme.darkTheme,
      home: MainNavigationShell(permissionService: permissionService),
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
