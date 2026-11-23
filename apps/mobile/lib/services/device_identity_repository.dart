import 'dart:convert';
import 'package:shared_preferences/shared_preferences.dart';
import '../models/device_identity.dart';
import '../utils/uuid_generator.dart';
import 'secure_credential_store.dart';

/// Contract for managing locally persisted device installation identity.
abstract class DeviceIdentityRepository {
  /// Loads existing identity or creates a new stable installation UUID.
  Future<DeviceIdentity> getOrCreateIdentity();

  /// Persists updated identity after backend registration.
  Future<void> saveIdentity(DeviceIdentity identity);

  /// Clears stored identity (e.g. on full app reset).
  Future<void> clearIdentity();
}

/// Production implementation of [DeviceIdentityRepository] using [SharedPreferencesAsync]
/// for non-sensitive identity metadata and [SecureCredentialStore] for bearer tokens.
/// Enforces anonymous installation UUIDs without hardware fingerprinting.
/// Includes graceful in-memory fallback when platform storage is uninitialized (e.g. unit/widget test environments).
class LocalDeviceIdentityRepository implements DeviceIdentityRepository {
  static const String identityKey = 'talkbridge_device_identity_v1';
  static const String deviceTokenSecretKey = 'talkbridge_device_token_secret_v1';

  final SharedPreferencesAsync? _asyncPrefs;
  final SecureCredentialStore _secureStore;
  final Map<String, String> _memorySecureFallback = {};
  DeviceIdentity? _fallbackMemoryIdentity;

  LocalDeviceIdentityRepository({
    SharedPreferencesAsync? prefs,
    SecureCredentialStore? secureStore,
  })  : _asyncPrefs = prefs,
        _secureStore = secureStore ?? FlutterSecureCredentialStore();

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
    String? secureToken;
    try {
      secureToken = await _secureStore.read(deviceTokenSecretKey);
    } catch (_) {}
    secureToken ??= _memorySecureFallback[deviceTokenSecretKey];

    if (p != null) {
      try {
        final jsonString = await p.getString(identityKey);
        if (jsonString != null && jsonString.trim().isNotEmpty) {
          final map = jsonDecode(jsonString) as Map<String, dynamic>;
          final legacyToken = map['device_token'] as String?;

          // Migration: If legacy plaintext token existed in SharedPreferences,
          // migrate to secure store and scrub from SharedPreferences
          if (legacyToken != null && legacyToken.isNotEmpty) {
            if (secureToken == null || secureToken.isEmpty) {
              secureToken = legacyToken;
              _memorySecureFallback[deviceTokenSecretKey] = legacyToken;
              await _secureStore.write(deviceTokenSecretKey, legacyToken);
            }
            map.remove('device_token');
            await p.setString(identityKey, jsonEncode(map));
          }

          final identityWithoutToken = DeviceIdentity.fromMap(map);
          return identityWithoutToken.copyWith(deviceToken: secureToken);
        }
      } catch (_) {
        // Fall through to generation
      }
    } else if (_fallbackMemoryIdentity != null) {
      if (secureToken != null && secureToken.isNotEmpty) {
        return _fallbackMemoryIdentity!.copyWith(deviceToken: secureToken);
      }
      return _fallbackMemoryIdentity!;
    }

    final newInstallId = generateUuidV4();
    final newIdentity = DeviceIdentity.initial(newInstallId).copyWith(deviceToken: secureToken);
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

    // Securely persist device bearer credential
    if (identity.deviceToken != null && identity.deviceToken!.isNotEmpty) {
      _memorySecureFallback[deviceTokenSecretKey] = identity.deviceToken!;
      try {
        await _secureStore.write(deviceTokenSecretKey, identity.deviceToken!);
      } catch (_) {}
    }

    // Persist non-sensitive metadata in SharedPreferences without plaintext token
    final p = _getPrefs();
    if (p != null) {
      try {
        final sanitizedMap = identity.toMap()..remove('device_token');
        await p.setString(identityKey, jsonEncode(sanitizedMap));
      } catch (e) {
        throw Exception('Failed to persist device identity: $e');
      }
    }
  }

  @override
  Future<void> clearIdentity() async {
    _fallbackMemoryIdentity = null;
    _memorySecureFallback.remove(deviceTokenSecretKey);
    try {
      await _secureStore.delete(deviceTokenSecretKey);
    } catch (_) {}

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
