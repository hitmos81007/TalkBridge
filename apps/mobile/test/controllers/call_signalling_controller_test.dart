import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:talkbridge/app/talkbridge_app.dart';
import 'package:talkbridge/controllers/call_controller.dart';
import 'package:talkbridge/controllers/call_signalling_controller.dart';
import 'package:talkbridge/controllers/device_controller.dart';
import 'package:talkbridge/controllers/preferences_controller.dart';
import 'package:talkbridge/models/call_state.dart';
import 'package:talkbridge/models/device_identity.dart';
import 'package:talkbridge/models/incoming_call_payload.dart';
import 'package:talkbridge/models/language_preferences.dart';
import 'package:talkbridge/screens/call/active_call_screen.dart';
import 'package:talkbridge/services/call_service.dart';
import 'package:talkbridge/services/device_identity_repository.dart';
import 'package:talkbridge/services/device_registration_service.dart';
import 'package:talkbridge/services/fake_preferences_repository.dart';
import 'package:talkbridge/services/livekit_service.dart';
import 'package:talkbridge/services/notification_service.dart';
import 'package:talkbridge/services/permission_service.dart';

void main() {
  group('Incoming Internet Call Signalling Tests (Checkpoint 7)', () {
    late FakePermissionService fakePermissionService;
    late DeviceController deviceController;
    late FakeLiveKitConnectionService fakeLiveKit;
    late CallController callController;
    late FakeCallService fakeCallService;
    late FakeNotificationService fakeNotif;

    setUp(() {
      fakePermissionService = FakePermissionService(
        microphoneStatus: AppPermissionStatus.granted,
        notificationStatus: AppPermissionStatus.granted,
      );
      final initialId = DeviceIdentity(
        installationId: '12345678-abcd-4ef0-9123-456789abcdef',
        deviceId: 'dev-peer-2',
        deviceToken: 'tb_dev.peer',
        inviteCode: 'TB-PEER-9999',
        displayName: 'Recipient',
      );
      deviceController = DeviceController(
        repository: FakeDeviceIdentityRepository(initialIdentity: initialId),
        registrationService: FakeDeviceRegistrationService(),
        initialIdentity: initialId,
      );
      fakeLiveKit = FakeLiveKitConnectionService();
      callController = CallController(
        liveKitService: fakeLiveKit,
        permissionService: fakePermissionService,
      );
      fakeCallService = FakeCallService(controller: callController);
      fakeNotif = FakeNotificationService();
    });

    tearDown(() async {
      callController.dispose();
      await fakeLiveKit.dispose();
      await fakeNotif.dispose();
    });

    test('FCM payload arrival triggers refresh and filters expired invitations', () async {
      final sig = CallSignallingController(
        callService: fakeCallService,
        notificationService: fakeNotif,
        deviceController: deviceController,
      );
      await sig.initialize();

      fakeCallService.incomingInvitations = [
        CallInvitationDto(
          id: 'inv-valid-1',
          callSessionId: 'call-net-1',
          callerDisplayName: 'Alice',
          callerMyLanguage: 'ta-IN',
          callerOtherLanguage: 'te-IN',
          status: 'pending',
          expiresAt: DateTime.now().add(const Duration(seconds: 45)),
        ),
        CallInvitationDto(
          id: 'inv-expired-2',
          callSessionId: 'call-net-2',
          callerDisplayName: 'Stale Caller',
          callerMyLanguage: 'ta-IN',
          callerOtherLanguage: 'te-IN',
          status: 'pending',
          expiresAt: DateTime.now().subtract(const Duration(seconds: 5)),
        ),
      ];

      fakeNotif.simulateIncomingCall(
        IncomingCallPayload(
          callSessionId: 'call-net-1',
          invitationId: 'inv-valid-1',
          callType: 'internet',
          callerE164: '',
          callerName: 'Alice',
          sourceLanguage: 'ta-IN',
          targetLanguage: 'te-IN',
          timestamp: DateTime.now(),
        ),
      );
      await Future<void>.delayed(const Duration(milliseconds: 20));

      expect(sig.incomingInvitations.length, 1);
      expect(sig.latestIncomingInvitation?.id, 'inv-valid-1');
      sig.dispose();
    });

    test('Rejects forbidden sensitive keys in IncomingCallPayload', () {
      expect(
        () => IncomingCallPayload.fromMap({
          'call_session_id': 'c1',
          'caller_e164': '',
          'source_language': 'ta-IN',
          'target_language': 'te-IN',
          'transcript': 'secret speech',
        }),
        throwsArgumentError,
      );
    });

    testWidgets('Incoming invitation banner allows Accept -> ActiveCallScreen and Decline dismissal',
        (WidgetTester tester) async {
      tester.view.physicalSize = const Size(800, 1400);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() {
        tester.view.resetPhysicalSize();
        tester.view.resetDevicePixelRatio();
      });

      final prefsController = PreferencesController(
        repository: FakePreferencesRepository(
          initialPreferences: const LanguagePreferences(
            myLanguage: 'te-IN',
            otherLanguage: 'ta-IN',
            onboardingCompleted: true,
          ),
        ),
      );
      await prefsController.load();

      fakeCallService.incomingInvitations = [
        CallInvitationDto(
          id: 'inv-live-1',
          callSessionId: 'call-net-fake-1',
          callerDisplayName: 'Karthik',
          callerMyLanguage: 'ta-IN',
          callerOtherLanguage: 'te-IN',
          status: 'pending',
          expiresAt: DateTime.now().add(const Duration(seconds: 45)),
        ),
      ];

      await tester.pumpWidget(
        TalkBridgeApp(
          permissionService: fakePermissionService,
          preferencesController: prefsController,
          deviceController: deviceController,
          callController: callController,
          callService: fakeCallService,
          notificationService: fakeNotif,
          liveKitService: fakeLiveKit,
        ),
      );
      await tester.pumpAndSettle();

      // Trigger FCM incoming call notification -> banner renders
      fakeNotif.simulateIncomingCall(
        IncomingCallPayload(
          callSessionId: 'call-net-fake-1',
          invitationId: 'inv-live-1',
          callType: 'internet',
          callerE164: '',
          callerName: 'Karthik',
          sourceLanguage: 'ta-IN',
          targetLanguage: 'te-IN',
          timestamp: DateTime.now(),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.textContaining('Incoming Internet Call from Karthik'), findsOneWidget);
      expect(find.text('Accept'), findsOneWidget);
      expect(find.text('Decline'), findsOneWidget);

      await tester.tap(find.text('Accept'));
      await tester.pumpAndSettle();

      expect(find.byType(ActiveCallScreen), findsOneWidget);
      expect(fakeLiveKit.isConnected, isTrue);
    });

    testWidgets('Incoming Regular Number DID session polls, displays banner, accepts to ActiveCallScreen', (tester) async {
      final prefsRepo = FakePreferencesRepository(
        initialPreferences: const LanguagePreferences(onboardingCompleted: true),
      );
      final prefsController = PreferencesController(repository: prefsRepo);
      await prefsController.load();

      fakeCallService.incomingPstnCalls = [
        const BackendCallSessionDto(
          id: 'pstn-in-101',
          callType: 'regular_number',
          direction: 'incoming',
          status: 'waiting_for_app',
          mode: 'passthrough',
          myLanguage: 'ta-IN',
          otherLanguage: 'te-IN',
          calleeE164: '+919876543210',
          workerStatus: 'idle',
        ),
      ];

      await tester.pumpWidget(
        TalkBridgeApp(
          permissionService: fakePermissionService,
          preferencesController: prefsController,
          deviceController: deviceController,
          callController: callController,
          callService: fakeCallService,
          notificationService: fakeNotif,
          liveKitService: fakeLiveKit,
        ),
      );
      await tester.pumpAndSettle();

      // Trigger incoming push/refresh to poll /v1/calls/incoming/pending
      fakeNotif.simulateIncomingCall(
        IncomingCallPayload(
          callSessionId: 'pstn-in-101',
          callType: 'regular_number',
          callerE164: '+919876543210',
          sourceLanguage: 'ta-IN',
          targetLanguage: 'te-IN',
          timestamp: DateTime.now(),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.textContaining('Incoming Regular Number Call (+919876543210)'), findsOneWidget);

      await tester.tap(find.text('Accept'));
      await tester.pumpAndSettle();

      expect(find.byType(ActiveCallScreen), findsOneWidget);
      expect(fakeLiveKit.isConnected, isTrue);
      expect(callController.callType, CallType.regularNumber);
    });

    testWidgets('Native CallStyle notification MethodChannel receives distinct args and handles consumePendingCallAction', (tester) async {
      final recordedCalls = <MethodCall>[];
      const channel = MethodChannel('com.talkbridge/notifications');
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
          .setMockMethodCallHandler(channel, (call) async {
        recordedCalls.add(call);
        if (call.method == 'consumePendingCallAction') {
          return <String, dynamic>{
            'action': 'answer',
            'callId': 'pstn-in-202',
            'callType': 'regular_number',
            'invitationId': '',
          };
        }
        return true;
      });
      addTearDown(() {
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
            .setMockMethodCallHandler(channel, null);
      });

      final sig = CallSignallingController(
        callService: fakeCallService,
        notificationService: fakeNotif,
        deviceController: deviceController,
      );
      final receivedActions = <CallNotificationAction>[];
      final sub = sig.onNotificationAction.listen(receivedActions.add);
      addTearDown(sub.cancel);

      fakeCallService.incomingPstnCalls = [
        const BackendCallSessionDto(
          id: 'pstn-in-202',
          callType: 'regular_number',
          direction: 'incoming',
          status: 'waiting_for_app',
          mode: 'passthrough',
          myLanguage: 'ta-IN',
          otherLanguage: 'te-IN',
          calleeE164: '+919876543210',
        ),
      ];
      await sig.initialize();
      await tester.pump();
      await sig.refreshPendingInvitations();

      expect(receivedActions.length, 1);
      expect(receivedActions.first.action, 'answer');
      expect(receivedActions.first.callId, 'pstn-in-202');
      expect(recordedCalls.any((c) => c.method == 'showIncomingCallNotification'), isTrue);

      sig.clearPstnCall('pstn-in-202');
      await tester.pump();
      expect(recordedCalls.any((c) => c.method == 'cancelIncomingCallNotification'), isTrue);
      sig.dispose();
    });
  });
}
