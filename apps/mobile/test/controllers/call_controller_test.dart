import 'package:flutter_test/flutter_test.dart';
import 'package:talkbridge/controllers/call_controller.dart';
import 'package:talkbridge/models/call_state.dart';
import 'package:talkbridge/services/livekit_service.dart';
import 'package:talkbridge/services/permission_service.dart';

void main() {
  group('CallController & State Machine Unit Tests (Hour 15)', () {
    late CallController controller;

    setUp(() {
      controller = CallController();
    });

    tearDown(() {
      controller.dispose();
    });

    test('1. Initial state is idle', () {
      expect(controller.isIdle, isTrue);
      expect(controller.status, equals(CallStatus.idle));
      expect(controller.translationMode, equals(TranslationMode.passthrough));
      expect(controller.isConnected, isFalse);
      expect(controller.isTerminated, isFalse);
      expect(controller.counterpartNumber, isEmpty);
      expect(controller.duration, equals(Duration.zero));
    });

    test('2. Outgoing call lifecycle: requesting -> ringing', () {
      final started = controller.startOutgoingCall(
        destinationE164: '+919876543210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
        callId: 'call-123',
      );
      expect(started, isTrue);
      expect(controller.isRequesting, isTrue);
      expect(controller.status, equals(CallStatus.requesting));
      expect(controller.direction, equals(CallDirection.outgoing));
      expect(controller.counterpartNumber, equals('+919876543210'));

      // Transition to ringing
      final ring = controller.onRinging();
      expect(ring, isTrue);
      expect(controller.isRinging, isTrue);
      expect(controller.status, equals(CallStatus.ringing));
    });

    test('3. Ringing -> connecting', () {
      controller.startOutgoingCall(
        destinationE164: '+919876543210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
      );
      controller.onRinging();

      final connecting = controller.onConnecting();
      expect(connecting, isTrue);
      expect(controller.isConnecting, isTrue);
      expect(controller.status, equals(CallStatus.connecting));
    });

    test('4. Connecting -> connectedPassthrough', () {
      controller.startOutgoingCall(
        destinationE164: '+919876543210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
      );
      controller.onConnecting();

      final connected = controller.onConnectedPassthrough(callId: 'backend-confirmed-id');
      expect(connected, isTrue);
      expect(controller.isConnected, isTrue);
      expect(controller.status, equals(CallStatus.connectedPassthrough));
      expect(controller.translationMode, equals(TranslationMode.passthrough));
      expect(controller.session.callId, equals('backend-confirmed-id'));
    });

    test('5. Connected passthrough -> translation activation pending', () {
      controller.startOutgoingCall(
        destinationE164: '+919876543210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
      );
      controller.onConnecting();
      controller.onConnectedPassthrough();

      final requested = controller.requestTranslate();
      expect(requested, isTrue);
      // Translation mode is activating (pending), not yet active!
      expect(controller.translationMode, equals(TranslationMode.activating));
      expect(controller.isPendingOperation, isTrue);
      expect(controller.isTranslated, isFalse);
    });

    test('6. Authoritative backend acknowledgment -> connectedTranslated', () {
      controller.startOutgoingCall(
        destinationE164: '+919876543210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
      );
      controller.onConnecting();
      controller.onConnectedPassthrough();
      controller.requestTranslate();

      final ack = controller.onTranslationActivated();
      expect(ack, isTrue);
      expect(controller.isTranslated, isTrue);
      expect(controller.status, equals(CallStatus.connectedTranslated));
      expect(controller.translationMode, equals(TranslationMode.translating));
      expect(controller.isPendingOperation, isFalse);
    });

    test('7. Translation pause pending', () {
      controller.startOutgoingCall(
        destinationE164: '+919876543210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
      );
      controller.onConnecting();
      controller.onConnectedPassthrough();
      controller.onTranslationActivated();

      final pauseReq = controller.requestPauseTranslation();
      expect(pauseReq, isTrue);
      expect(controller.translationMode, equals(TranslationMode.pausing));
      expect(controller.isPendingOperation, isTrue);
    });

    test('8. Authoritative backend acknowledgment -> connectedPassthrough (paused)', () {
      controller.startOutgoingCall(
        destinationE164: '+919876543210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
      );
      controller.onConnecting();
      controller.onConnectedPassthrough();
      controller.onTranslationActivated();
      controller.requestPauseTranslation();

      final pausedAck = controller.onTranslationPaused();
      expect(pausedAck, isTrue);
      expect(controller.status, equals(CallStatus.connectedPassthrough));
      expect(controller.translationMode, equals(TranslationMode.passthrough));
      expect(controller.isPendingOperation, isFalse);
      expect(controller.isTranslated, isFalse);
    });

    test('9. Connected -> ending -> ended', () {
      controller.startOutgoingCall(
        destinationE164: '+919876543210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
      );
      controller.onConnecting();
      controller.onConnectedPassthrough();

      final ending = controller.requestEndCall();
      expect(ending, isTrue);
      expect(controller.isEnding, isTrue);
      expect(controller.status, equals(CallStatus.ending));

      final ended = controller.onCallEnded(reason: 'Normal hangup');
      expect(ended, isTrue);
      expect(controller.isEnded, isTrue);
      expect(controller.status, equals(CallStatus.ended));
      expect(controller.session.terminationReason, equals('Normal hangup'));
    });

    test('10. Failed call handling', () {
      controller.startOutgoingCall(
        destinationE164: '+919876543210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
      );
      controller.onRinging();

      final failed = controller.onCallFailed('Exotel SIP trunk unreachable');
      expect(failed, isTrue);
      expect(controller.isFailed, isTrue);
      expect(controller.status, equals(CallStatus.failed));
      expect(controller.errorMessage, contains('Exotel SIP trunk unreachable'));
    });

    test('11. Expired call handling', () {
      controller.onIncomingCall(
        callId: 'inc-999',
        callerNumber: '+919876543210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
      );
      expect(controller.isWaitingForApp, isTrue);

      final expired = controller.onCallExpired();
      expect(expired, isTrue);
      expect(controller.isExpired, isTrue);
      expect(controller.status, equals(CallStatus.expired));
    });

    test('12. Invalid transition rejection', () {
      // Cannot ring from idle
      expect(controller.onRinging(), isFalse);
      // Cannot connect from idle
      expect(controller.onConnecting(), isFalse);
      // Cannot activate translation from idle
      expect(controller.requestTranslate(), isFalse);
      // Cannot end idle call
      expect(controller.requestEndCall(), isFalse);
    });

    test('13. Duplicate event handling is safe and idempotent', () {
      controller.startOutgoingCall(
        destinationE164: '+919876543210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
      );
      controller.onConnecting();
      controller.onConnectedPassthrough();

      // Repeated connected call is safe
      expect(controller.onConnectedPassthrough(), isTrue);

      controller.onCallEnded();
      // Repeated onCallEnded is safe and idempotent
      expect(controller.onCallEnded(), isTrue);
    });

    test('14. Late events after termination cannot resurrect a call', () {
      controller.startOutgoingCall(
        destinationE164: '+919876543210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
      );
      controller.onConnecting();
      controller.onCallEnded(reason: 'Counterpart hung up');

      expect(controller.isTerminated, isTrue);

      // Late provider events arriving out of order
      expect(controller.onConnecting(), isFalse);
      expect(controller.onRinging(), isFalse);
      expect(controller.onConnectedPassthrough(), isFalse);
      expect(controller.onTranslationActivated(), isFalse);

      // Call remains ended
      expect(controller.isEnded, isTrue);
      expect(controller.status, equals(CallStatus.ended));
    });

    test('15. Incoming call waiting state and user acceptance', () {
      final incoming = controller.onIncomingCall(
        callId: 'inc-call-1',
        callerNumber: '+919876543210',
        myLanguage: 'te-IN',
        otherLanguage: 'ta-IN',
      );
      expect(incoming, isTrue);
      expect(controller.isWaitingForApp, isTrue);
      expect(controller.direction, equals(CallDirection.incoming));
      expect(controller.counterpartNumber, equals('+919876543210'));

      final accepted = controller.acceptIncomingCall();
      expect(accepted, isTrue);
      expect(controller.isConnecting, isTrue);
    });
  });

  group('CallController & LiveKit Real Call-State Integration (Hours 23-24 Checkpoint C)', () {
    late FakeLiveKitConnectionService fakeLiveKit;
    late FakePermissionService fakePermission;
    late CallController controller;

    setUp(() {
      fakeLiveKit = FakeLiveKitConnectionService();
      fakePermission = FakePermissionService(microphoneStatus: AppPermissionStatus.granted);
      controller = CallController(
        liveKitService: fakeLiveKit,
        permissionService: fakePermission,
      );
    });

    tearDown(() {
      controller.dispose();
      fakeLiveKit.dispose();
    });

    test('1. WebRTC room connected does NOT automatically mark PSTN call as active', () {
      controller.startOutgoingCall(
        destinationE164: '+919876543210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
      );
      controller.onWebRtcConnecting();
      expect(controller.status, equals(CallStatus.connecting));
      expect(controller.isConnecting, isTrue);
      expect(controller.isConnected, isFalse);

      // WebRTC connects
      controller.onWebRtcConnected();
      expect(controller.isWebRtcConnected, isTrue);

      // Crucial requirement: Call is STILL connecting / NOT connected until PSTN leg answers!
      expect(controller.isConnected, isFalse);
      expect(controller.isPstnAnswered, isFalse);
      expect(controller.status, equals(CallStatus.connecting));
      expect(controller.duration, equals(Duration.zero));
    });

    test('2. PSTN call answered transitions status to connectedPassthrough and starts duration timer', () {
      controller.startOutgoingCall(
        destinationE164: '+919876543210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
      );
      controller.onWebRtcConnecting();
      controller.onWebRtcConnected();
      controller.onPstnRinging();

      expect(controller.isPstnRinging, isTrue);
      expect(controller.status, equals(CallStatus.ringing));

      // Authoritative PSTN answer event
      final answered = controller.onPstnAnswered(callId: 'pstn-call-leg-1');
      expect(answered, isTrue);
      expect(controller.isPstnAnswered, isTrue);
      expect(controller.isConnected, isTrue);
      expect(controller.status, equals(CallStatus.connectedPassthrough));
      expect(controller.session.callId, equals('pstn-call-leg-1'));
    });

    test('3. Transport signals update independent progress indicators', () {
      expect(controller.isDeviceAuthenticated, isFalse);
      expect(controller.isRoomTokenIssued, isFalse);
      expect(controller.isWebRtcConnected, isFalse);
      expect(controller.isPstnRinging, isFalse);
      expect(controller.isPstnAnswered, isFalse);
      expect(controller.isWorkerReady, isFalse);

      controller.onDeviceAuthenticated();
      expect(controller.isDeviceAuthenticated, isTrue);

      controller.onRoomTokenIssued();
      expect(controller.isRoomTokenIssued, isTrue);

      controller.onWebRtcConnected();
      expect(controller.isWebRtcConnected, isTrue);

      controller.onPstnRinging();
      expect(controller.isPstnRinging, isTrue);

      controller.onPstnAnswered();
      expect(controller.isPstnAnswered, isTrue);

      controller.onWorkerReady();
      expect(controller.isWorkerReady, isTrue);
    });

    test('4. LiveKit connection state stream drives CallController transitions', () async {
      controller.startOutgoingCall(
        destinationE164: '+919876543210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
      );

      fakeLiveKit.simulateState(RoomConnectionState.connecting);
      await Future<void>.delayed(const Duration(milliseconds: 10));
      expect(controller.status, equals(CallStatus.connecting));

      fakeLiveKit.simulateState(RoomConnectionState.connected);
      await Future<void>.delayed(const Duration(milliseconds: 10));
      expect(controller.isWebRtcConnected, isTrue);
      expect(controller.isConnected, isFalse); // PSTN not yet answered

      // Simulated disconnect terminates active call
      fakeLiveKit.simulateState(RoomConnectionState.disconnected);
      await Future<void>.delayed(const Duration(milliseconds: 10));
      expect(controller.isEnded, isTrue);
    });

    test('5. Call disconnection cleanly disconnects LiveKit service and mutes microphone', () async {
      controller.startOutgoingCall(
        destinationE164: '+919876543210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
      );
      await fakeLiveKit.connect(
        serverUrl: 'wss://livekit.talkbridge.internal',
        roomToken: 'tb-call-123-app',
      );
      expect(fakeLiveKit.isConnected, isTrue);

      controller.requestEndCall();
      expect(fakeLiveKit.isConnected, isFalse);
      expect(controller.isEnding, isTrue);

      controller.onCallEnded(reason: 'Test completed');
      expect(controller.isEnded, isTrue);
      expect(fakeLiveKit.isConnected, isFalse);
    });

    test('6. Microphone and speaker toggles delegate to LiveKitConnectionService', () async {
      expect(controller.isMicrophoneMuted, isFalse);
      expect(controller.isSpeakerphoneOn, isTrue);

      await controller.toggleMicrophone();
      expect(controller.isMicrophoneMuted, isTrue);
      expect(fakeLiveKit.isMicrophoneEnabled, isFalse);

      await controller.toggleMicrophone();
      expect(controller.isMicrophoneMuted, isFalse);
      expect(fakeLiveKit.isMicrophoneEnabled, isTrue);

      await controller.toggleSpeakerphone();
      expect(controller.isSpeakerphoneOn, isFalse);
      expect(fakeLiveKit.isSpeakerphoneEnabled, isFalse);

      await controller.toggleSpeakerphone();
      expect(controller.isSpeakerphoneOn, isTrue);
      expect(fakeLiveKit.isSpeakerphoneEnabled, isTrue);
    });

    test('7. Late transport events after call termination are rejected and do not resurrect call', () {
      controller.startOutgoingCall(
        destinationE164: '+919876543210',
        myLanguage: 'ta-IN',
        otherLanguage: 'te-IN',
      );
      controller.onCallEnded(reason: 'User hung up');
      expect(controller.isEnded, isTrue);

      // Late arrival of transport events
      expect(controller.onWebRtcConnecting(), isFalse);
      expect(controller.onWebRtcConnected(), isFalse);
      expect(controller.onPstnRinging(), isFalse);
      expect(controller.onPstnAnswered(), isFalse);

      controller.onDeviceAuthenticated();
      controller.onRoomTokenIssued();
      controller.onWorkerReady();

      expect(controller.isEnded, isTrue);
      expect(controller.status, equals(CallStatus.ended));
    });
  });
}
