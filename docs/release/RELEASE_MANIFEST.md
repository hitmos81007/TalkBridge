# TalkBridge — Android Release Artifact Manifest

**Build Date:** 2026-11-26  
**Application ID:** `com.talkbridge.prototype`  
**Version:** `1.0.0+1` (`apps/mobile/pubspec.yaml`)  
**Signing Status:** Development-signed fallback (`debug` keystore used because `apps/mobile/android/key.properties` is not yet provisioned by user; do NOT distribute to Google Play Store until signed with a user-created release keystore).

| Artifact | Path (relative to `apps/mobile/`) | Size (Bytes) | SHA-256 |
|---|---|---:|---|
| Debug APK | `build/app/outputs/flutter-apk/app-debug.apk` | `233,059,678` | `CB5038B9A2B6AEFB4D9A6274FB0ECED6FC7D73463BEB673E9303ED07246400C9` |
| Release APK | `build/app/outputs/flutter-apk/app-release.apk` | `100,008,350` | `4481B3B5FD424D37296934366B0778203F9BFF86DFA22F81D6343D8C96159EF9` |

## Reproducible Production Release Command
Once `apps/mobile/android/key.jks` and `apps/mobile/android/key.properties` are created locally:
```powershell
cd apps/mobile
flutter build apk --release --dart-define=TALKBRIDGE_API_BASE_URL=https://<your-production-domain>
```
