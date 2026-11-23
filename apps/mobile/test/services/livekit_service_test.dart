import 'package:flutter_test/flutter_test.dart';
import 'package:talkbridge/services/livekit_service.dart';

void main() {
  group('LiveKitConnectionService Unit Tests (Hours 19-20 Checkpoints C & D)', () {
    test('Initial connection state is disconnected', () {
      final service = FakeLiveKitConnectionService();
      expect(service.connectionState, equals(RoomConnectionState.disconnected));
      expect(service.isConnected, isFalse);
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

    test('Toggling microphone updates microphone state', () async {
      final service = FakeLiveKitConnectionService();
      expect(service.microphoneEnabled, isTrue);

      await service.setMicrophoneEnabled(false);
      expect(service.microphoneEnabled, isFalse);

      await service.setMicrophoneEnabled(true);
      expect(service.microphoneEnabled, isTrue);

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

    test('Disconnecting sets state back to disconnected', () async {
      final service = FakeLiveKitConnectionService();
      await service.connect(
        serverUrl: 'wss://livekit.talkbridge.internal',
        roomToken: 'token_123',
      );
      expect(service.isConnected, isTrue);

      await service.disconnect();
      expect(service.connectionState, equals(RoomConnectionState.disconnected));
      expect(service.isConnected, isFalse);

      await service.dispose();
    });
  });
}
