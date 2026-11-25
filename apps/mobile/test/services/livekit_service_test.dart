import 'package:flutter_test/flutter_test.dart';
import 'package:talkbridge/services/livekit_service.dart';
import 'package:talkbridge/services/permission_service.dart';

void main() {
  group('LiveKitConnectionService Unit Tests (Hours 21-22 Checkpoint B)', () {
    test('Initial connection state is disconnected with microphone disabled', () {
      final service = FakeLiveKitConnectionService();
      expect(service.connectionState, equals(RoomConnectionState.disconnected));
      expect(service.isConnected, isFalse);
      expect(service.isMicrophoneEnabled, isFalse);
      expect(service.isSpeakerphoneEnabled, isTrue);
    });

    test('Successful connect updates state to connecting then connected', () async {
      final service = FakeLiveKitConnectionService();
      final states = <RoomConnectionState>[];
      final sub = service.connectionStateStream.listen(states.add);

      await service.connect(
        serverUrl: 'wss://livekit.talkbridge.internal',
        roomToken: 'valid_jwt_token_app_room',
      );
      await Future<void>.delayed(const Duration(milliseconds: 20));

      expect(service.connectionState, equals(RoomConnectionState.connected));
      expect(service.isConnected, isTrue);
      expect(service.lastConnectedServerUrl, equals('wss://livekit.talkbridge.internal'));
      expect(service.lastConnectedRoomToken, equals('valid_jwt_token_app_room'));
      expect(states, containsAllInOrder([RoomConnectionState.connecting, RoomConnectionState.connected]));

      await sub.cancel();
      await service.dispose();
    });

    test('Two-room isolation: connect throws ArgumentError if targeting PSTN room', () async {
      final service = FakeLiveKitConnectionService();

      expect(
        () => service.connect(
          serverUrl: 'wss://livekit.talkbridge.internal',
          roomToken: 'tb-call-1234-pstn-token',
        ),
        throwsArgumentError,
      );

      expect(
        () => service.connect(
          serverUrl: 'wss://livekit.talkbridge.internal/tb-call-1234-pstn',
          roomToken: 'valid_token',
        ),
        throwsArgumentError,
      );

      await service.dispose();
    });

    test('Failed connection throws and resets state to disconnected', () async {
      final service = FakeLiveKitConnectionService(shouldFailConnect: true);
      final states = <RoomConnectionState>[];
      final sub = service.connectionStateStream.listen(states.add);

      expect(
        () => service.connect(
          serverUrl: 'wss://unreachable.livekit.com',
          roomToken: 'token',
        ),
        throwsA(isA<Exception>()),
      );

      await Future<void>.delayed(const Duration(milliseconds: 20));
      expect(service.connectionState, equals(RoomConnectionState.disconnected));
      expect(service.isConnected, isFalse);

      await sub.cancel();
      await service.dispose();
    });

    test('publishMicrophone succeeds when microphone permission is granted', () async {
      final service = FakeLiveKitConnectionService();
      final fakePermission = FakePermissionService(microphoneStatus: AppPermissionStatus.granted);

      final micStates = <bool>[];
      final sub = service.microphoneStateStream.listen(micStates.add);

      final published = await service.publishMicrophone(permissionService: fakePermission);
      await Future<void>.delayed(const Duration(milliseconds: 10));

      expect(published, isTrue);
      expect(service.isMicrophoneEnabled, isTrue);
      expect(micStates, contains(true));

      await sub.cancel();
      await service.dispose();
    });

    test('publishMicrophone fails and keeps mic disabled when permission is denied', () async {
      final service = FakeLiveKitConnectionService();
      final fakePermission = FakePermissionService(microphoneStatus: AppPermissionStatus.denied);

      final published = await service.publishMicrophone(permissionService: fakePermission);
      expect(published, isFalse);
      expect(service.isMicrophoneEnabled, isFalse);

      await service.dispose();
    });

    test('Toggling microphone updates microphone state and stream', () async {
      final service = FakeLiveKitConnectionService();
      expect(service.isMicrophoneEnabled, isFalse);

      final micStates = <bool>[];
      final sub = service.microphoneStateStream.listen(micStates.add);

      await service.setMicrophoneEnabled(true);
      expect(service.isMicrophoneEnabled, isTrue);

      await service.setMicrophoneEnabled(false);
      expect(service.isMicrophoneEnabled, isFalse);

      expect(micStates, equals([true, false]));

      await sub.cancel();
      await service.dispose();
    });

    test('Toggling speakerphone updates speakerphone state and stream', () async {
      final service = FakeLiveKitConnectionService();
      expect(service.isSpeakerphoneEnabled, isTrue);

      final speakerStates = <bool>[];
      final sub = service.speakerphoneStateStream.listen(speakerStates.add);

      await service.setSpeakerphoneEnabled(false);
      expect(service.isSpeakerphoneEnabled, isFalse);

      await service.setSpeakerphoneEnabled(true);
      expect(service.isSpeakerphoneEnabled, isTrue);

      expect(speakerStates, equals([false, true]));

      await sub.cancel();
      await service.dispose();
    });

    test('Remote track events broadcast on remoteTrackStream', () async {
      final service = FakeLiveKitConnectionService();
      final tracks = <RemoteTrackEvent>[];
      final sub = service.remoteTrackStream.listen(tracks.add);

      const event = RemoteTrackEvent(
        participantIdentity: 'ai-interpreter-agent',
        trackSid: 'TR_audio_synth_te',
        isSubscribed: true,
        isMuted: false,
      );

      service.simulateRemoteTrack(event);
      await Future<void>.delayed(const Duration(milliseconds: 10));

      expect(tracks.length, equals(1));
      expect(tracks.first.participantIdentity, equals('ai-interpreter-agent'));
      expect(tracks.first.trackSid, equals('TR_audio_synth_te'));
      expect(tracks.first.isSubscribed, isTrue);

      await sub.cancel();
      await service.dispose();
    });

    test('Disconnecting sets state back to disconnected and disables mic', () async {
      final service = FakeLiveKitConnectionService();
      await service.connect(
        serverUrl: 'wss://livekit.talkbridge.internal',
        roomToken: 'token_123',
      );
      expect(service.isConnected, isTrue);

      await service.setMicrophoneEnabled(true);
      expect(service.isMicrophoneEnabled, isTrue);

      await service.disconnect();
      expect(service.connectionState, equals(RoomConnectionState.disconnected));
      expect(service.isConnected, isFalse);
      expect(service.isMicrophoneEnabled, isFalse);

      await service.dispose();
    });
  });
}
