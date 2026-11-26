import 'dart:async';
import 'dart:convert';
import 'package:livekit_client/livekit_client.dart';
import '../models/caption_event.dart';
import 'permission_service.dart';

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

  /// Requests microphone permission contextually and publishes the audio track if granted.
  Future<bool> publishMicrophone({required PermissionService permissionService});

  /// Toggles local microphone publication (mute / unmute).
  Future<void> setMicrophoneEnabled(bool enabled);

  /// Toggles speakerphone vs. earpiece audio routing where supported.
  Future<void> setSpeakerphoneEnabled(bool enabled);

  /// Stream of connection state updates.
  Stream<RoomConnectionState> get connectionStateStream;

  /// Stream of remote participant audio tracks (e.g. from translation pipeline).
  Stream<RemoteTrackEvent> get remoteTrackStream;

  /// Stream of live caption events received over LiveKit data channel (`tb.captions`).
  Stream<CaptionEntry> get captionStream;

  /// Stream of worker status events received over LiveKit data channel (`tb.worker_status`).
  Stream<WorkerStatusDataEvent> get workerStatusStream;

  /// Stream of microphone mute/unmute state changes.
  Stream<bool> get microphoneStateStream;

  /// Stream of speakerphone/earpiece state changes.
  Stream<bool> get speakerphoneStateStream;

  /// Current active connection state.
  RoomConnectionState get connectionState;

  /// Whether client is currently in connected state.
  bool get isConnected;

  /// Whether local microphone is currently unmuted and publishing.
  bool get isMicrophoneEnabled;

  /// Whether audio output is currently routed to speakerphone.
  bool get isSpeakerphoneEnabled;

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
  final StreamController<CaptionEntry> _captionController =
      StreamController<CaptionEntry>.broadcast();
  final StreamController<WorkerStatusDataEvent> _workerStatusController =
      StreamController<WorkerStatusDataEvent>.broadcast();
  final StreamController<bool> _microphoneController =
      StreamController<bool>.broadcast();
  final StreamController<bool> _speakerphoneController =
      StreamController<bool>.broadcast();

  RoomConnectionState _state = RoomConnectionState.disconnected;
  bool _isMicrophoneEnabled = false;
  bool _isSpeakerphoneEnabled = true;

  @override
  RoomConnectionState get connectionState => _state;

  @override
  bool get isConnected => _state == RoomConnectionState.connected;

  @override
  bool get isMicrophoneEnabled => _isMicrophoneEnabled;

  @override
  bool get isSpeakerphoneEnabled => _isSpeakerphoneEnabled;

  @override
  Stream<RoomConnectionState> get connectionStateStream => _stateController.stream;

  @override
  Stream<RemoteTrackEvent> get remoteTrackStream => _trackController.stream;

  @override
  Stream<CaptionEntry> get captionStream => _captionController.stream;

  @override
  Stream<WorkerStatusDataEvent> get workerStatusStream => _workerStatusController.stream;

  @override
  Stream<bool> get microphoneStateStream => _microphoneController.stream;

  @override
  Stream<bool> get speakerphoneStateStream => _speakerphoneController.stream;

  void _updateState(RoomConnectionState newState) {
    if (_state != newState) {
      _state = newState;
      _stateController.add(newState);
    }
  }

  @override
  Future<void> connect({required String serverUrl, required String roomToken}) async {
    // Two-room defense: Never allow mobile clients to target PSTN room
    if (serverUrl.contains('-pstn') || roomToken.contains('-pstn')) {
      throw ArgumentError('Mobile client is restricted to App rooms only. PSTN rooms are forbidden.');
    }

    if (_state == RoomConnectionState.connecting || _state == RoomConnectionState.connected) {
      return;
    }

    _updateState(RoomConnectionState.connecting);

    try {
      await _listener?.dispose();
      _listener = null;

      _room ??= Room(
        roomOptions: const RoomOptions(
          adaptiveStream: true,
          dynacast: true,
        ),
      );

      _listener = _room!.createListener();

      _listener!
        ..on<RoomDisconnectedEvent>((event) {
          _isMicrophoneEnabled = false;
          _microphoneController.add(false);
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
        })
        ..on<DataReceivedEvent>((event) {
          try {
            final text = utf8.decode(event.data);
            final jsonMap = jsonDecode(text);
            if (jsonMap is Map<String, dynamic>) {
              final caption = CaptionEntry.tryParseJson(jsonMap);
              if (caption != null) {
                _captionController.add(caption);
              }
              final workerStatus = WorkerStatusDataEvent.tryParseJson(jsonMap);
              if (workerStatus != null) {
                _workerStatusController.add(workerStatus);
              }
            }
          } catch (_) {
            // Ignore non-JSON or corrupted packets safely
          }
        });

      await _room!.connect(serverUrl, roomToken).timeout(
            const Duration(seconds: 15),
          );
      _updateState(RoomConnectionState.connected);
    } catch (e) {
      _isMicrophoneEnabled = false;
      _microphoneController.add(false);
      _updateState(RoomConnectionState.disconnected);
      rethrow;
    }
  }

  @override
  Future<bool> publishMicrophone({required PermissionService permissionService}) async {
    final status = await permissionService.requestMicrophonePermission();
    if (status != AppPermissionStatus.granted) {
      _isMicrophoneEnabled = false;
      _microphoneController.add(false);
      return false;
    }

    if (_room != null && _state == RoomConnectionState.connected) {
      await _room!.localParticipant?.setMicrophoneEnabled(true);
      _isMicrophoneEnabled = true;
      _microphoneController.add(true);
      return true;
    }
    return false;
  }

  @override
  Future<void> setMicrophoneEnabled(bool enabled) async {
    if (_room != null && _state == RoomConnectionState.connected) {
      await _room!.localParticipant?.setMicrophoneEnabled(enabled);
    }
    _isMicrophoneEnabled = enabled;
    _microphoneController.add(enabled);
  }

  @override
  Future<void> setSpeakerphoneEnabled(bool enabled) async {
    try {
      await AudioManager.instance.setSpeakerOutputPreferred(enabled);
    } catch (_) {}
    _isSpeakerphoneEnabled = enabled;
    _speakerphoneController.add(enabled);
  }

  @override
  Future<void> disconnect() async {
    try {
      if (_isMicrophoneEnabled) {
        await _room?.localParticipant?.setMicrophoneEnabled(false);
      }
      await _room?.disconnect();
    } catch (_) {}
    _isMicrophoneEnabled = false;
    _microphoneController.add(false);
    _updateState(RoomConnectionState.disconnected);
  }

  @override
  Future<void> dispose() async {
    await disconnect();
    await _listener?.dispose();
    await _room?.dispose();
    await _stateController.close();
    await _trackController.close();
    await _captionController.close();
    await _workerStatusController.close();
    await _microphoneController.close();
    await _speakerphoneController.close();
  }
}

/// In-memory fake for automated unit and widget testing without native WebRTC drivers.
class FakeLiveKitConnectionService implements LiveKitConnectionService {
  final StreamController<RoomConnectionState> _stateController =
      StreamController<RoomConnectionState>.broadcast();
  final StreamController<RemoteTrackEvent> _trackController =
      StreamController<RemoteTrackEvent>.broadcast();
  final StreamController<CaptionEntry> _captionController =
      StreamController<CaptionEntry>.broadcast();
  final StreamController<WorkerStatusDataEvent> _workerStatusController =
      StreamController<WorkerStatusDataEvent>.broadcast();
  final StreamController<bool> _microphoneController =
      StreamController<bool>.broadcast();
  final StreamController<bool> _speakerphoneController =
      StreamController<bool>.broadcast();

  RoomConnectionState _state = RoomConnectionState.disconnected;
  bool _isMicrophoneEnabled = false;
  bool _isSpeakerphoneEnabled = true;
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
  bool get isMicrophoneEnabled => _isMicrophoneEnabled;

  @override
  bool get isSpeakerphoneEnabled => _isSpeakerphoneEnabled;

  @override
  Stream<RoomConnectionState> get connectionStateStream => _stateController.stream;

  @override
  Stream<RemoteTrackEvent> get remoteTrackStream => _trackController.stream;

  @override
  Stream<CaptionEntry> get captionStream => _captionController.stream;

  @override
  Stream<WorkerStatusDataEvent> get workerStatusStream => _workerStatusController.stream;

  @override
  Stream<bool> get microphoneStateStream => _microphoneController.stream;

  @override
  Stream<bool> get speakerphoneStateStream => _speakerphoneController.stream;

  void simulateState(RoomConnectionState newState) {
    _state = newState;
    _stateController.add(newState);
  }

  void simulateRemoteTrack(RemoteTrackEvent event) {
    _trackController.add(event);
  }

  void simulateMicrophoneState(bool enabled) {
    _isMicrophoneEnabled = enabled;
    _microphoneController.add(enabled);
  }

  void simulateSpeakerphoneState(bool enabled) {
    _isSpeakerphoneEnabled = enabled;
    _speakerphoneController.add(enabled);
  }

  void simulateCaption(CaptionEntry caption) {
    _captionController.add(caption);
  }

  void simulateWorkerStatus(WorkerStatusDataEvent event) {
    _workerStatusController.add(event);
  }

  @override
  Future<void> connect({required String serverUrl, required String roomToken}) async {
    if (serverUrl.contains('-pstn') || roomToken.contains('-pstn')) {
      throw ArgumentError('Mobile client is restricted to App rooms only. PSTN rooms are forbidden.');
    }

    simulateState(RoomConnectionState.connecting);
    await Future<void>.delayed(const Duration(milliseconds: 10));

    if (shouldFailConnect) {
      _isMicrophoneEnabled = false;
      _microphoneController.add(false);
      simulateState(RoomConnectionState.disconnected);
      throw Exception('Simulated LiveKit connection failure');
    }

    lastConnectedServerUrl = serverUrl;
    lastConnectedRoomToken = roomToken;
    simulateState(RoomConnectionState.connected);
  }

  @override
  Future<bool> publishMicrophone({required PermissionService permissionService}) async {
    final status = await permissionService.requestMicrophonePermission();
    if (status != AppPermissionStatus.granted) {
      _isMicrophoneEnabled = false;
      _microphoneController.add(false);
      return false;
    }
    _isMicrophoneEnabled = true;
    _microphoneController.add(true);
    return true;
  }

  @override
  Future<void> setMicrophoneEnabled(bool enabled) async {
    _isMicrophoneEnabled = enabled;
    _microphoneController.add(enabled);
  }

  @override
  Future<void> setSpeakerphoneEnabled(bool enabled) async {
    _isSpeakerphoneEnabled = enabled;
    _speakerphoneController.add(enabled);
  }

  @override
  Future<void> disconnect() async {
    _isMicrophoneEnabled = false;
    _microphoneController.add(false);
    simulateState(RoomConnectionState.disconnected);
  }

  @override
  Future<void> dispose() async {
    await _stateController.close();
    await _trackController.close();
    await _captionController.close();
    await _workerStatusController.close();
    await _microphoneController.close();
    await _speakerphoneController.close();
  }
}
