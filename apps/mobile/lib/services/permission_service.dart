import 'package:permission_handler/permission_handler.dart' as ph;

/// High-level permission statuses for TalkBridge.
enum AppPermissionStatus {
  /// Permission has been granted by the user.
  granted,

  /// Permission was denied, but user may be asked again.
  denied,

  /// Permission was permanently denied. User must enable via system settings.
  permanentlyDenied,

  /// Permission is restricted (e.g. parental controls, enterprise policy).
  restricted,

  /// Permission is not supported on this device/OS level.
  unsupported,
}

/// Abstract contract for checking and requesting platform permissions.
abstract class PermissionService {
  /// Check current microphone permission status without requesting.
  Future<AppPermissionStatus> checkMicrophonePermission();

  /// Request microphone permission from the user.
  Future<AppPermissionStatus> requestMicrophonePermission();

  /// Check current notification permission status without requesting.
  Future<AppPermissionStatus> checkNotificationPermission();

  /// Request notification permission from the user.
  Future<AppPermissionStatus> requestNotificationPermission();

  /// Check current location permission status without requesting.
  Future<AppPermissionStatus> checkLocationPermission();

  /// Request on-demand location permission from the user.
  Future<AppPermissionStatus> requestLocationPermission();

  /// Open application settings page in system settings.
  Future<bool> openAppSettings();
}

/// Production implementation of [PermissionService] using `permission_handler`.
class DevicePermissionService implements PermissionService {
  const DevicePermissionService();

  @override
  Future<AppPermissionStatus> checkMicrophonePermission() async {
    final status = await ph.Permission.microphone.status;
    return _mapStatus(status);
  }

  @override
  Future<AppPermissionStatus> requestMicrophonePermission() async {
    final status = await ph.Permission.microphone.request();
    return _mapStatus(status);
  }

  @override
  Future<AppPermissionStatus> checkNotificationPermission() async {
    final status = await ph.Permission.notification.status;
    return _mapStatus(status);
  }

  @override
  Future<AppPermissionStatus> requestNotificationPermission() async {
    final status = await ph.Permission.notification.request();
    return _mapStatus(status);
  }

  @override
  Future<AppPermissionStatus> checkLocationPermission() async {
    final status = await ph.Permission.locationWhenInUse.status;
    return _mapStatus(status);
  }

  @override
  Future<AppPermissionStatus> requestLocationPermission() async {
    final status = await ph.Permission.locationWhenInUse.request();
    return _mapStatus(status);
  }

  @override
  Future<bool> openAppSettings() async {
    return ph.openAppSettings();
  }

  static AppPermissionStatus _mapStatus(ph.PermissionStatus status) {
    switch (status) {
      case ph.PermissionStatus.granted:
      case ph.PermissionStatus.limited:
        return AppPermissionStatus.granted;
      case ph.PermissionStatus.denied:
        return AppPermissionStatus.denied;
      case ph.PermissionStatus.permanentlyDenied:
        return AppPermissionStatus.permanentlyDenied;
      case ph.PermissionStatus.restricted:
        return AppPermissionStatus.restricted;
      case ph.PermissionStatus.provisional:
        return AppPermissionStatus.granted;
    }
  }
}

/// Testable fake implementation of [PermissionService] for unit and widget tests.
class FakePermissionService implements PermissionService {
  AppPermissionStatus microphoneStatus;
  AppPermissionStatus notificationStatus;
  AppPermissionStatus locationStatus;
  bool appSettingsOpened = false;
  int microphoneRequestCount = 0;
  int notificationRequestCount = 0;
  int locationRequestCount = 0;

  FakePermissionService({
    this.microphoneStatus = AppPermissionStatus.denied,
    this.notificationStatus = AppPermissionStatus.denied,
    this.locationStatus = AppPermissionStatus.denied,
  });

  @override
  Future<AppPermissionStatus> checkMicrophonePermission() async {
    return microphoneStatus;
  }

  @override
  Future<AppPermissionStatus> requestMicrophonePermission() async {
    microphoneRequestCount++;
    return microphoneStatus;
  }

  @override
  Future<AppPermissionStatus> checkNotificationPermission() async {
    return notificationStatus;
  }

  @override
  Future<AppPermissionStatus> requestNotificationPermission() async {
    notificationRequestCount++;
    return notificationStatus;
  }

  @override
  Future<AppPermissionStatus> checkLocationPermission() async {
    return locationStatus;
  }

  @override
  Future<AppPermissionStatus> requestLocationPermission() async {
    locationRequestCount++;
    return locationStatus;
  }

  @override
  Future<bool> openAppSettings() async {
    appSettingsOpened = true;
    return true;
  }
}
