# SmartAgri — Android APK Verification & Device Test Report

**Date:** 2026-12-14  
**APK Path:** `c:\Projects\SmartAgri\frontend\android\app\build\outputs\apk\debug\app-debug.apk`  
**APK Size / Timestamp:** `11,093,667` bytes (`12/14/2026 10:38:03 PM`)  
**Connected Test Device:** `motorola edge 60 fusion` (`ADB serial: ZA223HZ4WP`, Android `17`, API SDK `37`)

---

## 1. APK Build, Signature & Integrity Checks

| Check | Result | Details |
|---|---|---|
| Frontend production bundle | **PASS** | `npm run build` (`tsc -b && vite build`) exited `0`; `oxlint` `0` errors (`6` pre-existing warnings) |
| Capacitor Android sync | **PASS** | `npx cap sync android` synced `@capacitor/camera@8.2.3`, `@capacitor/push-notifications@8.1.2`, and `dist/` in `2.22s` |
| Gradle debug build | **PASS** | `.\gradlew.bat assembleDebug --no-daemon` succeeded (`BUILD SUCCESSFUL in 55s`, 153 tasks) |
| ZIP archive integrity | **PASS** | `zipfile.testzip() == None` across `1,050` APK entries; `AndroidManifest.xml` & `assets/public/index.html` present |
| Baked API endpoints in APK JS | **VERIFIED** | Bundle contains `https://smartagri-o2gw.onrender.com/api` and `https://smartagri-ai-78su.onrender.com` (matches `frontend/.env.production`) |
| APK Signature (`apksigner`) | **PASS** | `Verified using v2 scheme (APK Signature Scheme v2): true` (`1` debug signer) |

---

## 2. Package Metadata & Permissions (`aapt2` & `dumpsys package`)

- **Package Name:** `com.agrismart.app` (`versionCode=1`, `versionName=1.0`)
- **SDK Levels:** `minSdkVersion=24`, `targetSdkVersion=36`, `compileSdkVersion=36`
- **Launchable Activity:** `com.agrismart.app.MainActivity`
- **Camera Hardware & FileProvider:**
  - `uses-feature`: `android.hardware.camera` (`required=true`)
  - `IONCAMRFileProvider` (`com.agrismart.app.camera.provider`) + `androidx.core.content.FileProvider` (`com.agrismart.app.fileprovider`) registered
- **Granted Permissions Observed on Device (`ZA223HZ4WP`):**
  - `android.permission.CAMERA`: **`granted=true`**
  - `android.permission.INTERNET`: **`granted=true`**
  - `android.permission.ACCESS_NETWORK_STATE`: **`granted=true`**
  - `android.permission.POST_NOTIFICATIONS`: **`granted=true`**
  - `android.permission.VIBRATE`, `WAKE_LOCK`, `RECEIVE_BOOT_COMPLETED`: **`granted=true`**
  - `READ_EXTERNAL_STORAGE` / `WRITE_EXTERNAL_STORAGE`: `granted=false` on Android 17 (expected; modern Android delegates gallery/file selection to system Photo Picker / `FileProvider` URIs without legacy broad storage permission).

---

## 3. Physical Device Install & Launch Verification (`ZA223HZ4WP`)

| Test | Status | Observed Result |
|---|---|---|
| `adb -s ZA223HZ4WP install -r app-debug.apk` | **PASS** | `Performing Streamed Install` -> `Success` |
| Cold activity launch (`am start -W`) | **PASS** | `Status: ok`, `LaunchState: COLD`, `TotalTime: 1094 ms` |
| WebView UI focus & hierarchy (`uiautomator dump`) | **PASS** | Focused `com.agrismart.app/.MainActivity`, WebView `com.agrismart.app:id/webview` rendered bounds `[0,128][1220,2655]` |
| Runtime logcat crash check (`FATAL EXCEPTION` / `AndroidRuntime`) | **PASS** | `0` fatal crashes or uncaught runtime exceptions observed |
| On-device interactive UI tapping / physical camera shutter | **PENDING MANUAL DEVICE TEST** | Automated ADB verified install, permissions, WebView boot, and zero crashes; physical camera capture of live leaves/produce and tapping through login/history UI on the handset was not driven interactively and must be verified manually after Render cloud redeploy |

---

## 4. Exact Installation Instructions

1. Enable **Developer Options → USB Debugging** on the Android handset and connect via USB.
2. Confirm device visibility and install the latest APK:
   ```powershell
   adb devices
   adb install -r "c:\Projects\SmartAgri\frontend\android\app\build\outputs\apk\debug\app-debug.apk"
   ```
3. Launch on device:
   ```powershell
   adb shell am start -n com.agrismart.app/.MainActivity
   ```
4. **Manual UI & Camera Checklist on Handset (after Render redeploy):**
   - Sign in on `/auth/login` and verify Dashboard telemetry + clickable navigation.
   - Open **Crop & Produce Scanner** (`/crop-health`) and **Leaf & Produce AI** (`/plant-disease`).
   - Toggle **Leaf Disease Detection** → capture/upload a leaf photo → confirm prediction card & **Recent Scans** history update.
   - Toggle **Fruit & Vegetable Detection** → capture/upload a fresh or rotten produce photo → confirm **Healthy / Rotten** badge & condition details (no invented biological disease names).
