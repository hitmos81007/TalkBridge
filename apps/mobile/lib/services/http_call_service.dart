import 'dart:convert';
import 'dart:io';
import '../config/app_config.dart';
import '../controllers/call_controller.dart';
import 'call_service.dart';

/// Production HTTP client connecting the Flutter app to the FastAPI call control plane
/// for both Mode A (Internet Call) and Mode B (Regular Number Call).
class HttpCallService implements CallService {
  final String baseUrl;
  final String? Function() bearerTokenProvider;
  final CallController? controller;
  final HttpClient? client;

  HttpCallService({
    String? baseUrl,
    required this.bearerTokenProvider,
    this.controller,
    this.client,
  }) : baseUrl = baseUrl ?? AppConfig.apiBaseUrl;

  Future<dynamic> _requestAny(
    String method,
    String path, {
    Map<String, dynamic>? body,
    Map<String, String>? extraHeaders,
  }) async {
    final token = bearerTokenProvider();
    if (token == null || token.isEmpty) {
      throw const CallServiceException(401, 'Device must register with TalkBridge backend first.');
    }

    final effectiveClient = client ?? HttpClient();
    effectiveClient.connectionTimeout = const Duration(seconds: 8);

    try {
      final uri = Uri.parse('$baseUrl$path');
      final req = await effectiveClient.openUrl(method, uri);
      req.headers.contentType = ContentType.json;
      req.headers.set(HttpHeaders.authorizationHeader, 'Bearer $token');
      extraHeaders?.forEach((k, v) => req.headers.set(k, v));
      if (body != null) {
        req.write(jsonEncode(body));
      }

      final resp = await req.close();
      final respBody = await resp.transform(utf8.decoder).join();
      final decoded = respBody.trim().isNotEmpty ? jsonDecode(respBody) : <String, dynamic>{};

      if (resp.statusCode >= 200 && resp.statusCode < 300) {
        return decoded;
      }

      final errMap = decoded is Map<String, dynamic> ? decoded : const <String, dynamic>{};
      final detail = errMap['detail']?.toString() ??
          errMap['error']?['message']?.toString() ??
          'Call request failed (${resp.statusCode})';
      throw CallServiceException(resp.statusCode, detail);
    } on CallServiceException {
      rethrow;
    } on SocketException {
      throw const CallServiceException(503, 'Cannot reach TalkBridge backend server.');
    } catch (e) {
      throw CallServiceException(500, 'Network error: $e');
    } finally {
      if (client == null) {
        effectiveClient.close();
      }
    }
  }

  Future<Map<String, dynamic>> _request(
    String method,
    String path, {
    Map<String, dynamic>? body,
    Map<String, String>? extraHeaders,
  }) async {
    final decoded = await _requestAny(method, path, body: body, extraHeaders: extraHeaders);
    if (decoded is Map<String, dynamic>) {
      return decoded;
    }
    return <String, dynamic>{};
  }

  @override
  Future<void> startOutgoingCall({
    required String destinationE164,
    required String myLanguage,
    required String otherLanguage,
  }) async {
    controller?.startOutgoingCall(
      destinationE164: destinationE164,
      myLanguage: myLanguage,
      otherLanguage: otherLanguage,
    );
    final data = await _request(
      'POST',
      '/v1/calls/outgoing',
      body: {
        'destination_e164': destinationE164,
        'my_language': myLanguage,
        'other_language': otherLanguage,
      },
      extraHeaders: {'Idempotency-Key': 'pstn-${DateTime.now().millisecondsSinceEpoch}'},
    );
    final session = BackendCallSessionDto.fromMap(data['session'] as Map<String, dynamic>);
    if (session.status == 'failed') {
      final msg = session.endReason == 'provider_sip_unconfigured'
          ? 'PSTN SIP telephony is not configured on this account (provider_sip_unconfigured).'
          : 'PSTN call failed: ${session.endReason ?? "unavailable"}';
      controller?.onCallFailed(msg);
      throw CallServiceException(503, msg, code: session.endReason);
    }
    final tok = data['app_room_token'] != null
        ? CallTokenDto.fromMap(data['app_room_token'] as Map<String, dynamic>)
        : null;
    if (tok != null) {
      controller?.onRoomTokenIssued(serverUrl: tok.serverUrl, roomToken: tok.token);
    }
    controller?.syncFromBackend(
      backendStatus: session.status,
      mode: session.mode,
      isWorkerReady: session.workerStatus == 'ready',
      callerConsented: session.callerConsented,
      peerConsented: session.peerConsented,
      endReason: session.endReason,
    );
  }

  @override
  Future<void> acceptIncomingCall(String callId) async {
    await acceptIncomingPstnCall(callId);
  }

  @override
  Future<List<BackendCallSessionDto>> fetchPendingIncomingPstnCalls() async {
    final decoded = await _requestAny('GET', '/v1/calls/incoming/pending');
    if (decoded is! List<dynamic>) return const [];
    return decoded
        .whereType<Map<String, dynamic>>()
        .map(BackendCallSessionDto.fromMap)
        .toList();
  }

  @override
  Future<PstnAcceptResultDto> acceptIncomingPstnCall(String callId) async {
    final data = await _request('POST', '/v1/calls/$callId/accept');
    final session = BackendCallSessionDto.fromMap(data['session'] as Map<String, dynamic>);
    final tok = data['app_room_token'] != null
        ? CallTokenDto.fromMap(data['app_room_token'] as Map<String, dynamic>)
        : null;
    controller?.acceptIncomingCall();
    if (tok != null) {
      controller?.onRoomTokenIssued(serverUrl: tok.serverUrl, roomToken: tok.token);
    }
    controller?.syncFromBackend(
      backendStatus: session.status,
      mode: session.mode,
      isWorkerReady: session.workerStatus == 'ready',
      callerConsented: session.callerConsented,
      peerConsented: session.peerConsented,
      endReason: session.endReason,
    );
    return PstnAcceptResultDto(session: session, appRoomToken: tok);
  }

  @override
  Future<void> rejectIncomingCall(String callId) async {
    await _request('POST', '/v1/calls/$callId/decline');
    controller?.rejectIncomingCall();
  }

  @override
  Future<void> requestTranslationActivation(String callId) async {
    final callType = controller?.callType.apiValue ?? 'regular_number';
    controller?.requestTranslate();
    try {
      final sess = await updateCallMode(
        callId: callId,
        callType: callType,
        mode: 'translated',
        consentNoticePlayed: true,
      );
      if (sess.mode == 'translated') {
        controller?.onTranslationActivated();
      } else {
        controller?.onTranslationPaused();
      }
    } catch (_) {
      controller?.onTranslationPaused();
      rethrow;
    }
  }

  @override
  Future<void> requestTranslationPause(String callId) async {
    final callType = controller?.callType.apiValue ?? 'regular_number';
    controller?.requestPauseTranslation();
    await updateCallMode(callId: callId, callType: callType, mode: 'passthrough');
    controller?.onTranslationPaused();
  }

  @override
  Future<void> endCall(String callId) async {
    final callType = controller?.callType.apiValue ?? 'regular_number';
    await endDualCall(callId: callId, callType: callType);
  }

  @override
  Future<InternetInviteResultDto> createInternetInvitation({
    required String recipientInviteCode,
    required String myLanguage,
    required String otherLanguage,
  }) async {
    final data = await _request(
      'POST',
      '/v1/internet-calls/invitations',
      body: {
        'recipient_invite_code': recipientInviteCode.trim().toUpperCase(),
        'my_language': myLanguage,
        'other_language': otherLanguage,
      },
      extraHeaders: {'Idempotency-Key': 'inv-${DateTime.now().millisecondsSinceEpoch}'},
    );
    return InternetInviteResultDto(
      invitation: CallInvitationDto.fromMap(data['invitation'] as Map<String, dynamic>),
      session: BackendCallSessionDto.fromMap(data['session'] as Map<String, dynamic>),
      appRoomToken: data['app_room_token'] != null
          ? CallTokenDto.fromMap(data['app_room_token'] as Map<String, dynamic>)
          : null,
    );
  }

  @override
  Future<PendingInvitationsDto> fetchPendingInvitations() async {
    final data = await _request('GET', '/v1/internet-calls/invitations/pending');
    final incomingRaw = data['incoming'] as List<dynamic>? ?? const [];
    final outgoingRaw = data['outgoing'] as List<dynamic>? ?? const [];
    final activeRaw = data['active_session'] as Map<String, dynamic>?;
    return PendingInvitationsDto(
      incoming: incomingRaw.map((e) => CallInvitationDto.fromMap(e as Map<String, dynamic>)).toList(),
      outgoing: outgoingRaw.map((e) => CallInvitationDto.fromMap(e as Map<String, dynamic>)).toList(),
      activeSession: activeRaw != null ? BackendCallSessionDto.fromMap(activeRaw) : null,
    );
  }

  @override
  Future<InternetAcceptResultDto> acceptInternetInvitation(String invitationId) async {
    final data = await _request('POST', '/v1/internet-calls/invitations/$invitationId/accept');
    return InternetAcceptResultDto(
      invitation: CallInvitationDto.fromMap(data['invitation'] as Map<String, dynamic>),
      session: BackendCallSessionDto.fromMap(data['session'] as Map<String, dynamic>),
      peerRoomToken: CallTokenDto.fromMap(data['peer_room_token'] as Map<String, dynamic>),
    );
  }

  @override
  Future<void> declineInternetInvitation(String invitationId) async {
    await _request('POST', '/v1/internet-calls/invitations/$invitationId/decline');
  }

  @override
  Future<void> cancelInternetInvitation(String invitationId) async {
    await _request('POST', '/v1/internet-calls/invitations/$invitationId/cancel');
  }

  @override
  Future<BackendCallSessionDto> confirmWebRtcConnected(String callId) async {
    final data = await _request('POST', '/v1/internet-calls/$callId/connected');
    return BackendCallSessionDto.fromMap(data);
  }

  @override
  Future<InternetConsentDto> submitInternetConsent(String callId, {bool consented = true}) async {
    final data = await _request(
      'POST',
      '/v1/internet-calls/$callId/consent',
      body: {'consented': consented},
    );
    return InternetConsentDto(
      session: BackendCallSessionDto.fromMap(data['session'] as Map<String, dynamic>),
      callerConsented: data['caller_consented'] as bool? ?? false,
      peerConsented: data['peer_consented'] as bool? ?? false,
      bothConsented: data['both_consented'] as bool? ?? false,
    );
  }

  @override
  Future<BackendCallSessionDto> fetchCallSession(String callId, {required String callType}) async {
    final path = callType == 'internet' ? '/v1/internet-calls/$callId' : '/v1/calls/$callId';
    final data = await _request('GET', path);
    return BackendCallSessionDto.fromMap(data);
  }

  @override
  Future<BackendCallSessionDto> updateCallMode({
    required String callId,
    required String callType,
    required String mode,
    bool consentNoticePlayed = false,
  }) async {
    final path = callType == 'internet' ? '/v1/internet-calls/$callId/mode' : '/v1/calls/$callId/mode';
    final body = callType == 'internet'
        ? {'mode': mode}
        : {
            'mode': mode,
            'consent_notice_played': consentNoticePlayed,
            'worker_ready': true,
          };
    final data = await _request('POST', path, body: body);
    return BackendCallSessionDto.fromMap(data['session'] as Map<String, dynamic>);
  }

  @override
  Future<void> endDualCall({required String callId, required String callType}) async {
    final path = callType == 'internet' ? '/v1/internet-calls/$callId/end' : '/v1/calls/$callId/end';
    await _request('POST', path, body: {'reason': 'user_hangup'});
    controller?.requestEndCall();
    controller?.onCallEnded(reason: 'Disconnected by user');
  }
}
