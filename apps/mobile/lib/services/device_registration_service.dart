import 'dart:convert';
import 'dart:io';
import '../config/app_config.dart';
import '../models/device_identity.dart';

/// Result object for device registration network operations.
class DeviceRegistrationResult {
  final bool success;
  final DeviceIdentity? identity;
  final String? errorMessage;

  const DeviceRegistrationResult._({
    required this.success,
    this.identity,
    this.errorMessage,
  });

  factory DeviceRegistrationResult.success(DeviceIdentity identity) {
    return DeviceRegistrationResult._(success: true, identity: identity);
  }

  factory DeviceRegistrationResult.failure(String errorMessage) {
    return DeviceRegistrationResult._(success: false, errorMessage: errorMessage);
  }
}

/// Abstract boundary for registering device installation with the backend.
abstract class DeviceRegistrationService {
  Future<DeviceRegistrationResult> registerDevice({
    required DeviceIdentity currentIdentity,
    String? displayName,
    String? phoneE164,
    String? fcmToken,
  });

  /// Registers or rotates an FCM push token for an authenticated device.
  Future<bool> registerPushToken({
    required String deviceId,
    required String bearerToken,
    required String fcmToken,
  });

  /// Rotates and returns a fresh shareable TB-XXXX-XXXX Internet Call invite code.
  Future<String?> rotateInviteCode({
    required String deviceId,
    required String bearerToken,
  });
}

/// Production implementation connecting to FastAPI control plane.
/// Uses standard [HttpClient] without unnecessary external dependencies.
class HttpDeviceRegistrationService implements DeviceRegistrationService {
  final String baseUrl;
  final HttpClient? client;

  HttpDeviceRegistrationService({
    String? baseUrl,
    this.client,
  }) : baseUrl = baseUrl ?? AppConfig.apiBaseUrl;

  @override
  Future<DeviceRegistrationResult> registerDevice({
    required DeviceIdentity currentIdentity,
    String? displayName,
    String? phoneE164,
    String? fcmToken,
  }) async {
    final effectiveClient = client ?? HttpClient();
    effectiveClient.connectionTimeout = const Duration(seconds: 8);

    try {
      final uri = Uri.parse('$baseUrl/v1/devices/register');
      final request = await effectiveClient.postUrl(uri);
      request.headers.contentType = ContentType.json;

      if (currentIdentity.deviceToken != null && currentIdentity.deviceToken!.isNotEmpty) {
        request.headers.set(HttpHeaders.authorizationHeader, 'Bearer ${currentIdentity.deviceToken}');
      }

      final bodyMap = <String, dynamic>{
        'installation_id': currentIdentity.installationId,
      };
      if (displayName != null) bodyMap['display_name'] = displayName;
      if (phoneE164 != null) bodyMap['phone_e164'] = phoneE164;
      if (fcmToken != null) bodyMap['fcm_token'] = fcmToken;

      final body = jsonEncode(bodyMap);

      request.write(body);
      final response = await request.close();
      final responseBody = await response.transform(utf8.decoder).join();

      if (response.statusCode == 200 || response.statusCode == 201) {
        final data = jsonDecode(responseBody) as Map<String, dynamic>;
        final updatedIdentity = currentIdentity.copyWith(
          deviceId: data['id'] as String?,
          assignedDid: data['assigned_did_e164'] as String?,
          displayName: data['display_name'] as String?,
          inviteCode: data['invite_code'] as String?,
          deviceToken: data['device_token'] as String?,
          registeredAt: data['created_at'] != null
              ? DateTime.tryParse(data['created_at'] as String)
              : DateTime.now(),
          lastSeenAt: data['last_seen_at'] != null
              ? DateTime.tryParse(data['last_seen_at'] as String)
              : DateTime.now(),
        );
        return DeviceRegistrationResult.success(updatedIdentity);
      } else {
        try {
          final errJson = jsonDecode(responseBody) as Map<String, dynamic>;
          final msg = errJson['error']?['message'] as String? ?? 'Registration rejected by backend';
          return DeviceRegistrationResult.failure(msg);
        } catch (_) {
          return DeviceRegistrationResult.failure('Backend returned error ${response.statusCode}');
        }
      }
    } on SocketException {
      return DeviceRegistrationResult.failure(
        'Unable to connect to TalkBridge backend. Ensure backend is running.',
      );
    } on HandshakeException {
      return DeviceRegistrationResult.failure(
        'TLS/SSL connection failed during registration.',
      );
    } catch (e) {
      return DeviceRegistrationResult.failure('Registration network error: $e');
    } finally {
      if (client == null) {
        effectiveClient.close();
      }
    }
  }

  @override
  Future<bool> registerPushToken({
    required String deviceId,
    required String bearerToken,
    required String fcmToken,
  }) async {
    final effectiveClient = client ?? HttpClient();
    effectiveClient.connectionTimeout = const Duration(seconds: 8);

    try {
      final uri = Uri.parse('$baseUrl/v1/devices/$deviceId/push-token');
      final request = await effectiveClient.postUrl(uri);
      request.headers.contentType = ContentType.json;
      request.headers.set(HttpHeaders.authorizationHeader, 'Bearer $bearerToken');

      final body = jsonEncode({
        'provider': 'fcm',
        'token': fcmToken,
      });

      request.write(body);
      final response = await request.close();
      return response.statusCode == 200 || response.statusCode == 201;
    } catch (_) {
      return false;
    } finally {
      if (client == null) {
        effectiveClient.close();
      }
    }
  }

  @override
  Future<String?> rotateInviteCode({
    required String deviceId,
    required String bearerToken,
  }) async {
    final effectiveClient = client ?? HttpClient();
    effectiveClient.connectionTimeout = const Duration(seconds: 8);

    try {
      final uri = Uri.parse('$baseUrl/v1/devices/$deviceId/invite-code/rotate');
      final request = await effectiveClient.postUrl(uri);
      request.headers.contentType = ContentType.json;
      request.headers.set(HttpHeaders.authorizationHeader, 'Bearer $bearerToken');
      final response = await request.close();
      final responseBody = await response.transform(utf8.decoder).join();
      if (response.statusCode == 200) {
        final data = jsonDecode(responseBody) as Map<String, dynamic>;
        return data['invite_code'] as String?;
      }
      return null;
    } catch (_) {
      return null;
    } finally {
      if (client == null) {
        effectiveClient.close();
      }
    }
  }
}

/// Test fake for unit and widget testing without real network I/O.
class FakeDeviceRegistrationService implements DeviceRegistrationService {
  bool shouldSucceed;
  String? failureMessage;
  String assignedDid;
  Duration delay;

  FakeDeviceRegistrationService({
    this.shouldSucceed = true,
    this.failureMessage,
    this.assignedDid = 'TalkBridge bridge number — pending allocation',
    this.delay = Duration.zero,
  });

  @override
  Future<DeviceRegistrationResult> registerDevice({
    required DeviceIdentity currentIdentity,
    String? displayName,
    String? phoneE164,
    String? fcmToken,
  }) async {
    if (delay > Duration.zero) {
      await Future<void>.delayed(delay);
    }

    if (!shouldSucceed) {
      return DeviceRegistrationResult.failure(
        failureMessage ?? 'Simulated registration network failure',
      );
    }

    final updated = currentIdentity.copyWith(
      deviceId: 'tb-dev-fake-1234-5678',
      assignedDid: assignedDid,
      displayName: displayName ?? currentIdentity.displayName ?? 'Demo Pixel 7',
      inviteCode: currentIdentity.inviteCode ?? 'TB-DEMO-2026',
      deviceToken: 'tb_dev_fake_token_abcdef123456',
      registeredAt: DateTime.now(),
      lastSeenAt: DateTime.now(),
    );

    return DeviceRegistrationResult.success(updated);
  }

  @override
  Future<bool> registerPushToken({
    required String deviceId,
    required String bearerToken,
    required String fcmToken,
  }) async {
    return shouldSucceed;
  }

  @override
  Future<String?> rotateInviteCode({
    required String deviceId,
    required String bearerToken,
  }) async {
    return shouldSucceed ? 'TB-ROT8-2026' : null;
  }
}
