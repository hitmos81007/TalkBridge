# TalkBridge Android APK Installation Guide

This guide covers three simple methods to install the TalkBridge APK on any Android phone.

---

## APK Locations

The application packages are located at:
- **Release APK (Recommended, ~95 MB):**  
  `c:\Users\mohit\Downloads\TalkBridge\apps\mobile\build\app\outputs\flutter-apk\app-release.apk`
- **Debug APK (~222 MB):**  
  `c:\Users\mohit\Downloads\TalkBridge\apps\mobile\build\app\outputs\flutter-apk\app-debug.apk`

---

## Method 1: Automated 1-Click Batch Installer (via USB)

A batch script is provided in the repository:
- **Script Path:** [install_apk.bat](file:///c:/Users/mohit/Downloads/TalkBridge/scripts/install_apk.bat)

### Instructions:
1. Connect your Android phone to your PC via a USB cable.
2. On your phone:
   - Go to **Settings > About Phone** and tap **Build Number** 7 times to enable **Developer Options**.
   - Go to **Settings > System / Developer Options** and enable:
     - **USB Debugging**
     - **Install via USB** (if prompted on Xiaomi / Realme / Oppo / Vivo).
3. Unlock the phone screen. A prompt will appear: **"Allow USB debugging?"** -> Check *"Always allow from this computer"* and tap **Allow**.
4. Double-click [install_apk.bat](file:///c:/Users/mohit/Downloads/TalkBridge/scripts/install_apk.bat).
5. The script automatically detects ADB, checks the connected device, and installs `app-release.apk`.

---

## Method 2: Manual ADB Command (Terminal)

Open PowerShell or Command Prompt on your computer and run:

```powershell
& "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe" install -r -d "c:\Users\mohit\Downloads\TalkBridge\apps\mobile\build\app\outputs\flutter-apk\app-release.apk"
```

If multiple phones are connected, specify the device ID:
```powershell
& "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe" -s <DEVICE_SERIAL> install -r -d "c:\Users\mohit\Downloads\TalkBridge\apps\mobile\build\app\outputs\flutter-apk\app-release.apk"
```

---

## Method 3: Direct Phone Installation (No PC / No Cable)

You can copy the APK directly onto the phone without needing ADB or developer options:

1. Copy `app-release.apk` to your phone via:
   - USB File Transfer (MTP) to `Download/` folder.
   - Google Drive, WhatsApp, or Telegram self-message.
   - Local Wi-Fi transfer (e.g. Quick Share / Nearby Share / LocalSend).
2. On the phone, open the **Files** / **File Manager** app.
3. Locate `app-release.apk` in **Downloads**.
4. Tap the APK to install.
5. If Android prompts *"For your security, your phone is not allowed to install unknown apps from this source"*:
   - Tap **Settings**.
   - Toggle **Allow from this source**.
   - Return and tap **Install**.
