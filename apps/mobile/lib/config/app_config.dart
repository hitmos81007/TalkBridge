/// Runtime API configuration injected via `--dart-define` (Sprint 7 Checkpoint 6).
///
/// Defaults to Android Emulator host loopback (`http://10.0.2.2:8000`) ONLY for local debug runs.
/// Non-local hosts (staging / production) strictly require `https://` unless
/// `--dart-define=TALKBRIDGE_ALLOW_INSECURE_HTTP=true` is explicitly supplied for trusted dev/test LANs.
class AppConfig {
  AppConfig._();

  static const String defaultDevBaseUrl = 'http://10.0.2.2:8000';

  static const String rawApiBaseUrl = String.fromEnvironment(
    'TALKBRIDGE_API_BASE_URL',
    defaultValue: defaultDevBaseUrl,
  );

  static const bool allowInsecureHttp = bool.fromEnvironment(
    'TALKBRIDGE_ALLOW_INSECURE_HTTP',
    defaultValue: false,
  );

  /// Validated backend base URL (trailing slashes normalized off).
  static String get apiBaseUrl => validateApiBaseUrl(
        rawApiBaseUrl,
        allowInsecureHttp: allowInsecureHttp,
      );

  /// Validates [rawUrl], enforcing HTTPS for remote/non-local endpoints.
  static String validateApiBaseUrl(
    String rawUrl, {
    bool allowInsecureHttp = false,
  }) {
    final trimmed = rawUrl.trim().replaceAll(RegExp(r'/+$'), '');
    if (trimmed.isEmpty) {
      throw const FormatException('TALKBRIDGE_API_BASE_URL cannot be empty');
    }
    final uri = Uri.tryParse(trimmed);
    if (uri == null || !uri.hasScheme || uri.host.isEmpty) {
      throw FormatException('Invalid TALKBRIDGE_API_BASE_URL: $rawUrl');
    }
    final scheme = uri.scheme.toLowerCase();
    if (scheme == 'https') {
      return trimmed;
    }
    if (scheme != 'http') {
      throw FormatException('Unsupported URL scheme "$scheme" for TALKBRIDGE_API_BASE_URL');
    }

    if (allowInsecureHttp || isTrustedLocalHost(uri.host)) {
      return trimmed;
    }

    throw FormatException(
      'Insecure HTTP base URL "${uri.host}" is blocked outside local development. Use HTTPS.',
    );
  }

  /// True for localhost, Android emulator host `10.0.2.2`, IPv6 loopback, or RFC1918 LAN targets.
  static bool isTrustedLocalHost(String host) {
    final lower = host.toLowerCase();
    if (lower == 'localhost' || lower == '127.0.0.1' || lower == '10.0.2.2' || lower == '::1') {
      return true;
    }
    final ipv4 = RegExp(r'^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$').firstMatch(lower);
    if (ipv4 != null) {
      final a = int.parse(ipv4.group(1)!);
      final b = int.parse(ipv4.group(2)!);
      if (a == 10 || a == 127) return true;
      if (a == 192 && b == 168) return true;
      if (a == 172 && b >= 16 && b <= 31) return true;
    }
    return false;
  }
}
