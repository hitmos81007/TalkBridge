import 'dart:async';
import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import '../models/incoming_call_payload.dart';

/// Contract for incoming call notification delivery and FCM lifecycle.
abstract class NotificationService {
  /// Initializes push notification subsystems.
  Future<void> initialize();

  /// Retrieves the current push token for device registration.
  Future<String?> getToken();

  /// Emits new tokens when Firebase rotates device registration tokens.
  Stream<String> get onTokenRefresh;

  /// Emits incoming call payloads delivered via high-priority push notifications.
  Stream<IncomingCallPayload> get onIncomingCall;

  /// Requests notification permissions from the host OS (Android 13+ / iOS).
  Future<bool> requestPermission();

  /// Whether Firebase messaging is fully configured and ready on this client.
  bool get isConfigured;

  /// Disposes active streams.
  Future<void> dispose();
}

/// Production implementation using official [FirebaseMessaging].
/// Gracefully handles missing Firebase project credentials (e.g. before google-services.json is provisioned).
class FirebaseNotificationService implements NotificationService {
  final StreamController<IncomingCallPayload> _incomingCallController =
      StreamController<IncomingCallPayload>.broadcast();
  final StreamController<String> _tokenRefreshController =
      StreamController<String>.broadcast();

  bool _isConfigured = false;
  StreamSubscription<RemoteMessage>? _messageSubscription;
  StreamSubscription<String>? _tokenSubscription;

  @override
  bool get isConfigured => _isConfigured;

  @override
  Stream<IncomingCallPayload> get onIncomingCall => _incomingCallController.stream;

  @override
  Stream<String> get onTokenRefresh => _tokenRefreshController.stream;

  @override
  Future<void> initialize() async {
    try {
      if (Firebase.apps.isEmpty) {
        // Safe check: if Firebase core has not been initialized with valid options,
        // catch and report honest unconfigured state rather than crashing app.
        try {
          await Firebase.initializeApp().timeout(
            const Duration(seconds: 2),
            onTimeout: () => Firebase.app(),
          );
        } catch (_) {
          _isConfigured = false;
          return;
        }
      }

      final messaging = FirebaseMessaging.instance;
      _isConfigured = true;

      // Handle token rotation
      _tokenSubscription = messaging.onTokenRefresh.listen((token) {
        _tokenRefreshController.add(token);
      });

      // Handle foreground notifications
      _messageSubscription = FirebaseMessaging.onMessage.listen((RemoteMessage message) {
        if (message.data.isNotEmpty) {
          final payload = IncomingCallPayload.fromMap(message.data);
          if (payload.callSessionId.isNotEmpty) {
            _incomingCallController.add(payload);
          }
        }
      });
    } catch (_) {
      _isConfigured = false;
    }
  }

  @override
  Future<String?> getToken() async {
    if (!_isConfigured) return null;
    try {
      return await FirebaseMessaging.instance.getToken().timeout(
            const Duration(seconds: 3),
            onTimeout: () => null,
          );
    } catch (_) {
      return null;
    }
  }

  @override
  Future<bool> requestPermission() async {
    if (!_isConfigured) return false;
    try {
      final settings = await FirebaseMessaging.instance.requestPermission(
        alert: true,
        badge: true,
        sound: true,
      );
      return settings.authorizationStatus == AuthorizationStatus.authorized ||
          settings.authorizationStatus == AuthorizationStatus.provisional;
    } catch (_) {
      return false;
    }
  }

  @override
  Future<void> dispose() async {
    await _messageSubscription?.cancel();
    await _tokenSubscription?.cancel();
    await _incomingCallController.close();
    await _tokenRefreshController.close();
  }
}

/// Test fake for simulated push notifications and testing incoming call handling.
class FakeNotificationService implements NotificationService {
  final StreamController<IncomingCallPayload> _incomingCallController =
      StreamController<IncomingCallPayload>.broadcast();
  final StreamController<String> _tokenRefreshController =
      StreamController<String>.broadcast();

  String? mockToken;
  bool permissionGranted;
  bool configured;

  FakeNotificationService({
    this.mockToken = 'fake_fcm_token_abcdef1234567890',
    this.permissionGranted = true,
    this.configured = true,
  });

  @override
  bool get isConfigured => configured;

  @override
  Stream<IncomingCallPayload> get onIncomingCall => _incomingCallController.stream;

  @override
  Stream<String> get onTokenRefresh => _tokenRefreshController.stream;

  @override
  Future<void> initialize() async {}

  @override
  Future<String?> getToken() async => mockToken;

  @override
  Future<bool> requestPermission() async => permissionGranted;

  /// Allows test suites to simulate an incoming telephone call notification.
  void simulateIncomingCall(IncomingCallPayload payload) {
    _incomingCallController.add(payload);
  }

  /// Allows test suites to simulate FCM token rotation.
  void simulateTokenRefresh(String newToken) {
    mockToken = newToken;
    _tokenRefreshController.add(newToken);
  }

  @override
  Future<void> dispose() async {
    await _incomingCallController.close();
    await _tokenRefreshController.close();
  }
}
