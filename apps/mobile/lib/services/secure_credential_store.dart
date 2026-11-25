import 'dart:async';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

/// Contract for securely storing sensitive cryptographic secrets and authentication credentials.
/// Hardware-backed via Android Keystore / iOS Keychain when available.
abstract class SecureCredentialStore {
  /// Reads a secure credential by key.
  Future<String?> read(String key);

  /// Writes a secure credential by key.
  Future<void> write(String key, String value);

  /// Deletes a secure credential by key.
  Future<void> delete(String key);

  /// Clears all stored credentials.
  Future<void> deleteAll();
}

/// Production implementation backed by [FlutterSecureStorage].
/// Uses Android KeyStore with resetOnError enabled.
/// Operates directly against native secure storage with zero in-memory fallbacks.
class FlutterSecureCredentialStore implements SecureCredentialStore {
  final FlutterSecureStorage _storage;

  const FlutterSecureCredentialStore({FlutterSecureStorage? storage})
      : _storage = storage ??
            const FlutterSecureStorage(
              aOptions: AndroidOptions(resetOnError: true),
            );

  @override
  Future<String?> read(String key) => _storage.read(key: key);

  @override
  Future<void> write(String key, String value) =>
      _storage.write(key: key, value: value);

  @override
  Future<void> delete(String key) => _storage.delete(key: key);

  @override
  Future<void> deleteAll() => _storage.deleteAll();
}

/// In-memory test fake for unit and widget testing.
class FakeSecureCredentialStore implements SecureCredentialStore {
  final Map<String, String> _store = {};

  FakeSecureCredentialStore({Map<String, String>? initialValues}) {
    if (initialValues != null) {
      _store.addAll(initialValues);
    }
  }

  @override
  Future<String?> read(String key) async => _store[key];

  @override
  Future<void> write(String key, String value) async {
    _store[key] = value;
  }

  @override
  Future<void> delete(String key) async {
    _store.remove(key);
  }

  @override
  Future<void> deleteAll() async {
    _store.clear();
  }
}
