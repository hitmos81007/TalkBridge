import 'package:shared_preferences/shared_preferences.dart';
import '../models/device_identity.dart';
import '../utils/uuid_generator.dart';

/// Contract for managing locally persisted device installation identity.
abstract class DeviceIdentityRepository {
  /// Loads existing identity or creates a new stable installation UUID.
  Future<DeviceIdentity> getOrCreateIdentity();

  /// Persists updated identity after backend registration.
  Future<void> saveIdentity(DeviceIdentity identity);

  /// Clears stored identity (e.g. on full app reset).
  Future<void> clearIdentity();
}

/// Production implementation of [DeviceIdentityRepository] using [SharedPreferencesAsync].
/// Enforces anonymous installation UUIDs without hardware fingerprinting.
/// Includes graceful in-memory fallback when platform storage is uninitialized (e.g. unit/widget test environments).
class LocalDeviceIdentityRepository implements DeviceIdentityRepository {
  static const String identityKey = 'talkbridge_device_identity_v1';

  final SharedPreferencesAsync? _asyncPrefs;
  DeviceIdentity? _fallbackMemoryIdentity;

  LocalDeviceIdentityRepository({SharedPreferencesAsync? prefs})
      : _asyncPrefs = prefs;

  SharedPreferencesAsync? _getPrefs() {
    try {
      return _asyncPrefs ?? SharedPreferencesAsync();
    } catch (_) {
      return null;
    }
  }

  @override
  Future<DeviceIdentity> getOrCreateIdentity() async {
    final p = _getPrefs();
    if (p != null) {
      try {
        final jsonString = await p.getString(identityKey);
        if (jsonString != null && jsonString.trim().isNotEmpty) {
          return DeviceIdentity.fromJson(jsonString);
        }
      } catch (_) {
        // Fall through to generation
      }
    } else if (_fallbackMemoryIdentity != null) {
      return _fallbackMemoryIdentity!;
    }

    final newInstallId = generateUuidV4();
    final newIdentity = DeviceIdentity.initial(newInstallId);
    _fallbackMemoryIdentity = newIdentity;
    if (p != null) {
      try {
        await saveIdentity(newIdentity);
      } catch (_) {
        // Non-fatal if saving fails temporarily
      }
    }
    return newIdentity;
  }

  @override
  Future<void> saveIdentity(DeviceIdentity identity) async {
    _fallbackMemoryIdentity = identity;
    final p = _getPrefs();
    if (p != null) {
      try {
        await p.setString(identityKey, identity.toJson());
      } catch (e) {
        throw Exception('Failed to persist device identity: $e');
      }
    }
  }

  @override
  Future<void> clearIdentity() async {
    _fallbackMemoryIdentity = null;
    final p = _getPrefs();
    if (p != null) {
      try {
        await p.remove(identityKey);
      } catch (_) {
        // Suppress cleanup error
      }
    }
  }
}

/// In-memory mock for automated tests.
class FakeDeviceIdentityRepository implements DeviceIdentityRepository {
  DeviceIdentity? _identity;

  FakeDeviceIdentityRepository({DeviceIdentity? initialIdentity})
      : _identity = initialIdentity;

  @override
  Future<DeviceIdentity> getOrCreateIdentity() async {
    _identity ??= DeviceIdentity.initial(generateUuidV4());
    return _identity!;
  }

  @override
  Future<void> saveIdentity(DeviceIdentity identity) async {
    _identity = identity;
  }

  @override
  Future<void> clearIdentity() async {
    _identity = null;
  }
}
