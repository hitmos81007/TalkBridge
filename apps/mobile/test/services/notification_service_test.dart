import 'package:flutter_test/flutter_test.dart';
import 'package:talkbridge/models/incoming_call_payload.dart';
import 'package:talkbridge/services/device_registration_service.dart';
import 'package:talkbridge/services/notification_service.dart';

void main() {
  group('NotificationService & Push Payload Tests (Hours 17-18 Checkpoint B)', () {
    test('IncomingCallPayload serialization and deserialization round-trip', () {
      final now = DateTime.now();
      final payload = IncomingCallPayload(
        callSessionId: 'sess-uuid-1234-5678',
        callerE164: '+919876543210',
        callerName: 'Sundar Pichai',
        sourceLanguage: 'ta-IN',
        targetLanguage: 'te-IN',
        timestamp: now,
      );

      final jsonStr = payload.toJson();
      final restored = IncomingCallPayload.fromJson(jsonStr);

      expect(restored.callSessionId, equals('sess-uuid-1234-5678'));
      expect(restored.callerE164, equals('+919876543210'));
      expect(restored.callerName, equals('Sundar Pichai'));
      expect(restored.sourceLanguage, equals('ta-IN'));
      expect(restored.targetLanguage, equals('te-IN'));
    });

    test('IncomingCallPayload parses FCM notification data map with fallback values', () {
      final fcmData = {
        'call_session_id': 'sess-fcm-999',
        'caller_e164': '+918047369999',
      };
      final payload = IncomingCallPayload.fromMap(fcmData);

      expect(payload.callSessionId, equals('sess-fcm-999'));
      expect(payload.callerE164, equals('+918047369999'));
      expect(payload.callerName, isNull);
      expect(payload.sourceLanguage, equals('ta-IN'));
      expect(payload.targetLanguage, equals('te-IN'));
    });

    test('FakeNotificationService provides tokens and permission grants', () async {
      final service = FakeNotificationService(
        mockToken: 'fcm_test_mock_token_123',
        permissionGranted: true,
      );

      expect(service.isConfigured, isTrue);
      expect(await service.getToken(), equals('fcm_test_mock_token_123'));
      expect(await service.requestPermission(), isTrue);
    });

    test('FakeNotificationService broadcasts incoming call events', () async {
      final service = FakeNotificationService();
      final received = <IncomingCallPayload>[];
      final sub = service.onIncomingCall.listen(received.add);

      final payload = IncomingCallPayload(
        callSessionId: 'sess-stream-test',
        callerE164: '+919988776655',
        sourceLanguage: 'ta-IN',
        targetLanguage: 'te-IN',
        timestamp: DateTime.now(),
      );

      service.simulateIncomingCall(payload);
      await Future<void>.delayed(const Duration(milliseconds: 20));

      expect(received.length, equals(1));
      expect(received.first.callSessionId, equals('sess-stream-test'));
      expect(received.first.callerE164, equals('+919988776655'));

      await sub.cancel();
      await service.dispose();
    });

    test('FakeNotificationService broadcasts token refresh events', () async {
      final service = FakeNotificationService();
      final tokens = <String>[];
      final sub = service.onTokenRefresh.listen(tokens.add);

      service.simulateTokenRefresh('rotated_fcm_token_456');
      await Future<void>.delayed(const Duration(milliseconds: 20));

      expect(tokens.length, equals(1));
      expect(tokens.first, equals('rotated_fcm_token_456'));
      expect(await service.getToken(), equals('rotated_fcm_token_456'));

      await sub.cancel();
      await service.dispose();
    });

    test('registerPushToken in FakeDeviceRegistrationService succeeds', () async {
      final registrationService = FakeDeviceRegistrationService(shouldSucceed: true);
      final result = await registrationService.registerPushToken(
        deviceId: 'dev-123',
        bearerToken: 'tb_dev.sample.token',
        fcmToken: 'fcm_valid_token_string_here',
      );
      expect(result, isTrue);
    });

    test('IncomingCallPayload rejects payloads containing forbidden sensitive fields', () {
      final sensitiveData = {
        'call_session_id': 'sess-fcm-999',
        'caller_e164': '+918047369999',
        'transcript': 'Hello this is private conversation audio',
      };
      expect(
        () => IncomingCallPayload.fromMap(sensitiveData),
        throwsArgumentError,
      );

      final tokenData = {
        'call_session_id': 'sess-fcm-999',
        'caller_e164': '+918047369999',
        'auth_token': 'secret_credentials',
      };
      expect(
        () => IncomingCallPayload.fromMap(tokenData),
        throwsArgumentError,
      );
    });
  });
}
