import 'package:flutter_test/flutter_test.dart';
import 'package:talkbridge/config/app_config.dart';

void main() {
  group('AppConfig URL validation', () {
    test('permits localhost, 10.0.2.2, and private RFC1918 LAN HTTP URLs in dev', () {
      expect(AppConfig.validateApiBaseUrl('http://10.0.2.2:8000/'), 'http://10.0.2.2:8000');
      expect(AppConfig.validateApiBaseUrl('http://127.0.0.1:8000'), 'http://127.0.0.1:8000');
      expect(AppConfig.validateApiBaseUrl('http://localhost:8000'), 'http://localhost:8000');
      expect(AppConfig.validateApiBaseUrl('http://192.168.1.42:8000'), 'http://192.168.1.42:8000');
    });

    test('permits HTTPS URLs for any production/staging host', () {
      expect(
        AppConfig.validateApiBaseUrl('https://api.talkbridge.example.com/'),
        'https://api.talkbridge.example.com',
      );
    });

    test('rejects insecure remote HTTP URLs unless explicitly overridden for dev testing', () {
      expect(
        () => AppConfig.validateApiBaseUrl('http://api.talkbridge.example.com'),
        throwsFormatException,
      );
      expect(
        AppConfig.validateApiBaseUrl(
          'http://api.talkbridge.example.com',
          allowInsecureHttp: true,
        ),
        'http://api.talkbridge.example.com',
      );
    });

    test('rejects empty or invalid URL schemes', () {
      expect(() => AppConfig.validateApiBaseUrl(''), throwsFormatException);
      expect(() => AppConfig.validateApiBaseUrl('ftp://example.com'), throwsFormatException);
    });
  });
}
