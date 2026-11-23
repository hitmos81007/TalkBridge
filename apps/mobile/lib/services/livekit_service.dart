import 'dart:async';
import 'package:livekit_client/livekit_client.dart';

/// Connection state for LiveKit media room.
enum RoomConnectionState {
  disconnected,
  connecting,
  connected,
  reconnecting,
}

/// Event representing remote audio/data track subscriptions.
class RemoteTrackEvent {
  final String participantIdentity;
  final String trackSid;
  final bool isSubscribed;
  final bool isMuted;

  const RemoteTrackEvent({
    required this.participantIdentity,
    required this.trackSid,
    required this.isSubscribed,
    this.isMuted = false,
  });
}

/// Abstract contract for real-time LiveKit audio communication.
abstract class LiveKitConnectionService {
  /// Connects to the designated isolated App room using a short-lived token.
  Future<void> connect({required String serverUrl, required String roomToken});

  /// Disconnects from the room and releases audio capture resources.
  Future<void> disconnect();

  /// Toggles local microphone publication.
  Future<void> setMicrophoneEnabled(bool enabled);

  /// Stream of connection state updates.
  Stream<RoomConnectionState> get connectionStateStream;

  /// Stream of remote participant audio tracks (e.g. from translation pipeline).
  Stream<RemoteTrackEvent> get remoteTrackStream;

  /// Current active connection state.
  RoomConnectionState get connectionState;

  /// Whether client is currently in connected state.
  bool get isConnected;

  /// Clean disposal of listeners and controllers.
  Future<void> dispose();
}

/// Production implementation using official [Room] from `package:livekit_client`.
class DefaultLiveKitConnectionService implements LiveKitConnectionService {
  Room? _room;
  EventsListener<RoomEvent>? _listener;

  final StreamController<RoomConnectionState> _stateController =
      StreamController<RoomConnectionState>.broadcast();
  final StreamController<RemoteTrackEvent> _trackController =
      StreamController<RemoteTrackEvent>.broadcast();

  RoomConnectionState _state = RoomConnectionState.disconnected;

  @override
  RoomConnectionState get connectionState => _state;

  @override
  bool get isConnected => _state == RoomConnectionState.connected;

  @override
  Stream<RoomConnectionState> get connectionStateStream => _stateController.stream;

  @override
  Stream<RemoteTrackEvent> get remoteTrackStream => _trackController.stream;

  void _updateState(RoomConnectionState newState) {
    if (_state != newState) {
      _state = newState;
      _stateController.add(newState);
    }
  }

  @override
  Future<void> connect({required String serverUrl, required String roomToken}) async {
    if (_state == RoomConnectionState.connecting || _state == RoomConnectionState.connected) {
      return;
    }

    _updateState(RoomConnectionState.connecting);

    try {
      _room ??= Room(
        roomOptions: const RoomOptions(
          adaptiveStream: true,
          dynacast: true,
        ),
      );

      _listener = _room!.createListener();

      _listener!
        ..on<RoomDisconnectedEvent>((event) {
          _updateState(RoomConnectionState.disconnected);
        })
        ..on<RoomReconnectingEvent>((event) {
          _updateState(RoomConnectionState.reconnecting);
        })
        ..on<RoomReconnectedEvent>((event) {
          _updateState(RoomConnectionState.connected);
        })
        ..on<TrackSubscribedEvent>((event) {
          _trackController.add(
            RemoteTrackEvent(
              participantIdentity: event.participant.identity,
              trackSid: event.track.sid ?? '',
              isSubscribed: true,
              isMuted: event.track.muted,
            ),
          );
        })
        ..on<TrackUnsubscribedEvent>((event) {
          _trackController.add(
            RemoteTrackEvent(
              participantIdentity: event.participant.identity,
              trackSid: event.track.sid ?? '',
              isSubscribed: false,
              isMuted: true,
            ),
          );
        });

      await _room!.connect(serverUrl, roomToken).timeout(
            const Duration(seconds: 15),
          );
      _updateState(RoomConnectionState.connected);
    } catch (e) {
      _updateState(RoomConnectionState.disconnected);
      rethrow;
    }
  }

  @override
  Future<void> setMicrophoneEnabled(bool enabled) async {
    if (_room != null && _state == RoomConnectionState.connected) {
      await _room!.localParticipant?.setMicrophoneEnabled(enabled);
    }
  }

  @override
  Future<void> disconnect() async {
    try {
      await _room?.disconnect();
    } catch (_) {}
    _updateState(RoomConnectionState.disconnected);
  }

  @override
  Future<void> dispose() async {
    await disconnect();
    await _listener?.dispose();
    await _room?.dispose();
    await _stateController.close();
    await _trackController.close();
  }
}

/// In-memory fake for automated unit and widget testing without native WebRTC drivers.
class FakeLiveKitConnectionService implements LiveKitConnectionService {
  final StreamController<RoomConnectionState> _stateController =
      StreamController<RoomConnectionState>.broadcast();
  final StreamController<RemoteTrackEvent> _trackController =
      StreamController<RemoteTrackEvent>.broadcast();

  RoomConnectionState _state = RoomConnectionState.disconnected;
  bool microphoneEnabled = true;
  bool shouldFailConnect;
  String? lastConnectedServerUrl;
  String? lastConnectedRoomToken;

  FakeLiveKitConnectionService({
    this.shouldFailConnect = false,
  });

  @override
  RoomConnectionState get connectionState => _state;

  @override
  bool get isConnected => _state == RoomConnectionState.connected;

  @override
  Stream<RoomConnectionState> get connectionStateStream => _stateController.stream;

  @override
  Stream<RemoteTrackEvent> get remoteTrackStream => _trackController.stream;

  void simulateState(RoomConnectionState newState) {
    _state = newState;
    _stateController.add(newState);
  }

  void simulateRemoteTrack(RemoteTrackEvent event) {
    _trackController.add(event);
  }

  @override
  Future<void> connect({required String serverUrl, required String roomToken}) async {
    simulateState(RoomConnectionState.connecting);
    await Future<void>.delayed(const Duration(milliseconds: 10));

    if (shouldFailConnect) {
      simulateState(RoomConnectionState.disconnected);
      throw Exception('Simulated LiveKit connection failure');
    }

    lastConnectedServerUrl = serverUrl;
    lastConnectedRoomToken = roomToken;
    simulateState(RoomConnectionState.connected);
  }

  @override
  Future<void> setMicrophoneEnabled(bool enabled) async {
    microphoneEnabled = enabled;
  }

  @override
  Future<void> disconnect() async {
    simulateState(RoomConnectionState.disconnected);
  }

  @override
  Future<void> dispose() async {
    await _stateController.close();
    await _trackController.close();
  }
}
