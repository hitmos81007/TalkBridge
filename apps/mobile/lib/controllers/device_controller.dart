import 'package:flutter/foundation.dart';
import '../models/device_identity.dart';
import '../services/device_identity_repository.dart';
import '../services/device_registration_service.dart';

/// Controller managing client device identity state and registration actions.
class DeviceController extends ChangeNotifier {
  final DeviceIdentityRepository repository;
  final DeviceRegistrationService registrationService;

  DeviceIdentity? _identity;
  bool _isLoading = false;
  String? _errorMessage;
  String? _successMessage;

  DeviceController({
    required this.repository,
    required this.registrationService,
    DeviceIdentity? initialIdentity,
  })  : _identity = initialIdentity;

  DeviceIdentity? get identity => _identity;
  bool get isLoading => _isLoading;
  String? get errorMessage => _errorMessage;
  String? get successMessage => _successMessage;
  bool get isRegistered => _identity?.isRegistered ?? false;

  /// Loads or creates the stable local installation identity.
  Future<void> initialize() async {
    if (_identity != null) return;
    _isLoading = true;
    notifyListeners();

    try {
      _identity = await repository.getOrCreateIdentity();
    } catch (e) {
      _errorMessage = 'Failed to load device identity: $e';
    } finally {
      _isLoading = false;
      notifyListeners();
    }
  }

  /// Registers or synchronizes device with the backend control plane.
  Future<bool> registerDevice({
    String? displayName,
    String? phoneE164,
    String? fcmToken,
  }) async {
    if (_identity == null) {
      await initialize();
    }
    if (_identity == null) {
      _errorMessage = 'Device identity not initialized';
      notifyListeners();
      return false;
    }

    _isLoading = true;
    _errorMessage = null;
    _successMessage = null;
    notifyListeners();

    final result = await registrationService.registerDevice(
      currentIdentity: _identity!,
      displayName: displayName,
      phoneE164: phoneE164,
      fcmToken: fcmToken,
    );

    _isLoading = false;

    if (result.success && result.identity != null) {
      _identity = result.identity;
      _errorMessage = null;
      _successMessage = 'Device registered successfully with TalkBridge';
      try {
        await repository.saveIdentity(_identity!);
      } catch (_) {
        // Non-fatal if local persistence fails
      }
      notifyListeners();
      return true;
    } else {
      _errorMessage = result.errorMessage ?? 'Device registration failed';
      _successMessage = null;
      notifyListeners();
      return false;
    }
  }

  /// Rotates the shareable Internet Call invite code with the backend.
  Future<bool> rotateInviteCode() async {
    final current = _identity;
    if (current == null || current.deviceId == null || current.deviceToken == null) {
      _errorMessage = 'Register your device first before rotating invite code.';
      notifyListeners();
      return false;
    }

    _isLoading = true;
    _errorMessage = null;
    _successMessage = null;
    notifyListeners();

    final rotated = await registrationService.rotateInviteCode(
      deviceId: current.deviceId!,
      bearerToken: current.deviceToken!,
    );
    _isLoading = false;

    if (rotated != null && rotated.isNotEmpty) {
      _identity = current.copyWith(inviteCode: rotated);
      _successMessage = 'Shareable invite code rotated';
      try {
        await repository.saveIdentity(_identity!);
      } catch (_) {}
      notifyListeners();
      return true;
    } else {
      _errorMessage = 'Failed to rotate invite code';
      notifyListeners();
      return false;
    }
  }

  /// Clears active alert / status messages.
  void clearMessages() {
    _errorMessage = null;
    _successMessage = null;
    notifyListeners();
  }
}
