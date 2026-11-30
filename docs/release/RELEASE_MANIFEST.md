# TalkBridge — Android Release Artifact Manifest

**Build Date:** 2026-11-30  
**Application ID:** `com.talkbridge.prototype`  
**Version:** `1.0.0+1` (`apps/mobile/pubspec.yaml`)  
**Production API Base URL:** `https://talkbridge-api-production-f6a84cac.up.railway.app`  
**Signing Status:** Development-signed fallback (`debug` keystore used because `apps/mobile/android/key.properties` is not yet provisioned by user; ready for direct testing and Firebase App Distribution).

| Artifact | Path (relative to `apps/mobile/`) | Size (Bytes) | SHA-256 |
|---|---|---:|---|
| Debug APK | `build/app/outputs/flutter-apk/app-debug.apk` | `233,059,678` | `CB5038B9A2B6AEFB4D9A6274FB0ECED6FC7D73463BEB673E9303ED07246400C9` |
| Release APK (Railway Live) | `build/app/outputs/flutter-apk/app-release.apk` | `100,008,350` | `06406CE4CEF3629377775DE2A08C6C5ADDBAC492E831818F1BA448BA54B64F5E` |

## Reproducible Production Release Command
Built with permanent Railway cloud endpoint:
```powershell
cd apps/mobile
flutter build apk --release --dart-define=TALKBRIDGE_API_BASE_URL=https://talkbridge-api-production-f6a84cac.up.railway.app
```
