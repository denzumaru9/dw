# DW Android in-app updater

## User experience

The Android app exposes **Periksa pembaruan** before login and after login. The owner taps it to check the official repository's latest published GitHub Release. If the installed version is behind, the app downloads the APK internally, checks the SHA-256 digest and size against the release manifest, and exposes **Pasang pembaruan**. The owner does not need to open Actions, find an artifact, download a ZIP, extract an APK, or repeat the manual artifact workflow.

Android's package installer still displays the system confirmation. On Android 8+ the owner may first need to allow installs from this app in Android settings. Silent installation is not available to an ordinary non-privileged application and is intentionally not attempted.

## Release contract

Every published release must contain:
- One APK whose package ID is `id.dw.terminal`.
- One `dw-update.json` manifest.
- An increasing integer `versionCode`.
- The same signing certificate as every previous production release.

Manifest:

```json
{
  "schema": 1,
  "applicationId": "id.dw.terminal",
  "versionCode": 2,
  "versionName": "0.2.0",
  "minSdk": 26,
  "apkAsset": "DW-Terminal-0.2.0.apk",
  "sha256": "<64 lowercase hex characters>",
  "releaseNotes": "Ringkasan perubahan versi."
}
```

The manifest is a release asset, not an Actions artifact. The updater accepts only HTTPS URLs on the official GitHub API/release asset hosts, limits metadata and APK sizes, validates the package ID and SDK requirement, downloads to app-private cache, and verifies the exact byte count and SHA-256 before opening the installer. It does not accept arbitrary URLs, external provider fallback, or a workflow artifact URL.

## Current blockers

- There is currently no published Android GitHub Release.
- The Android release build has no production signing configuration or owner-controlled keystore.
- A debug APK uses a different application ID and cannot be updated into the production package.
- Android's package installer must confirm the update; the app cannot bypass that confirmation.

Therefore the in-app check/download implementation can be built and tested now, but end-to-end upgrade acceptance remains **BLOCKED** until an owner-controlled signing identity and the first signed release are available. Never generate, upload, rotate, or expose signing credentials without the owner's separate approval.
