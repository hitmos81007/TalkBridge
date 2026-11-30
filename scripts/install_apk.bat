@echo off
setlocal

set SCRIPT_DIR=%~dp0
set APK_FILE=%SCRIPT_DIR%..\apps\mobile\build\app\outputs\flutter-apk\app-release.apk

echo ========================================================
echo             TalkBridge Android APK Installer            
echo ========================================================
echo.

if not exist "%APK_FILE%" (
    echo [ERROR] Release APK not found at:
    echo "%APK_FILE%"
    echo.
    echo Trying fallback to debug APK...
    set APK_FILE=%SCRIPT_DIR%..\apps\mobile\build\app\outputs\flutter-apk\app-debug.apk
    if not exist "%APK_FILE%" (
        echo [ERROR] No APK found. Please run 'flutter build apk --release' first.
        pause
        exit /b 1
    )
)

echo Target APK: "%APK_FILE%"
echo.

:: Try to find adb
where adb >nul 2>nul
if %ERRORLEVEL% equ 0 (
    set ADB_CMD=adb
) else (
    if exist "%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe" (
        set ADB_CMD="%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe"
    ) else (
        echo [ERROR] 'adb' was not found in PATH or at %LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe
        echo.
        echo Please ensure Android SDK platform-tools are installed or adb is in your PATH.
        echo Alternatively, copy the APK directly to your phone storage and open it.
        echo.
        pause
        exit /b 1
    )
)

echo Checking connected Android devices...
%ADB_CMD% devices
echo.

echo --------------------------------------------------------
echo NOTE: Ensure your Android phone has:
echo   1. 'Developer Options' enabled
echo   2. 'USB Debugging' enabled
echo   3. 'Install via USB' allowed (on Xiaomi/Realme/Oppo/Vivo devices)
echo   4. Phone screen unlocked and 'Allow USB debugging' accepted
echo --------------------------------------------------------
echo.

pause

echo.
echo Installing TalkBridge on connected device(s)...
%ADB_CMD% install -r -d "%APK_FILE%"

if %ERRORLEVEL% equ 0 (
    echo.
    echo ========================================================
    echo [SUCCESS] TalkBridge installed successfully!
    echo ========================================================
    echo.
    echo You can find 'TalkBridge' on your phone app drawer.
) else (
    echo.
    echo [FAIL] Installation failed (Error code: %ERRORLEVEL%).
    echo Please verify USB connection, permissions, or existing package conflicts.
)

echo.
pause
