# DW Terminal Android release procedure

## Current state

- Application ID: `id.dw.terminal`.
- Minimum Android version: API 26.
- The repository currently builds a debug APK in CI. The release build has no signing configuration or owner-provided signing material.
- A signed release APK/AAB is therefore **BLOCKED**. No keystore, alias, password, or signing secret is stored in this repository or GitHub Actions.
- Physical-device acceptance remains reserved for the consolidated final campaign. A successful debug build is not release or device acceptance.

## Owner-controlled signing

1. The owner creates or selects the production signing keystore in a trusted environment they control; a desktop computer is not an architectural prerequisite, but the key-generation and backup process must be secure.
2. Keep the keystore and its passwords outside the repository, Codespaces artifacts, issue/PR text, and logs. Maintain a separate owner-controlled backup of the keystore; losing it can prevent future updates signed with the same identity.
3. Confirm the application ID, version code/name, release notes, and the exact source commit intended for release.
4. Use an owner-controlled signing workflow to produce the signed release APK. If release signing is later automated, it requires a separate explicit approval for the signing integration and secure provider-secret handling. Do not commit the keystore or expose passwords in shell history, chat, logs, or workflow output.
5. Verify the generated artifact's signature with the Android SDK's `apksigner verify --verbose --print-certs` and record its SHA-256 digest alongside the source commit.
6. Keep the signed artifact private until the owner explicitly authorizes distribution. Signing does not authorize deployment, publication, or release.

## Current release gate

Before a signed candidate can be produced, the owner must separately authorize the signing integration and provide signing material through a secure local workflow. No secrets or credentials are requested by this document. Until that gate is met, use only the unsigned/debug CI artifact for internal engineering checks and do not describe it as a signed release.

## Device action boundary

The current Android device report is read-only and non-identifying. The app does not expose arbitrary shell execution or privileged device-control actions. Any future device action must have an explicit, narrow permission contract and user confirmation before execution.


## In-app update control

The Phone-First Android branch adds an owner-triggered **Periksa pembaruan**
control. It checks the latest published GitHub Release, reads the
`dw-update.json` asset, downloads the APK into app-private cache, verifies
the declared byte count and SHA-256, and hands the verified file to Android's
system package installer. This replaces the manual Actions-artifact download
workflow for ordinary app updates; the owner does not need to open Actions or
extract an artifact ZIP.

The system installer still requires confirmation. On Android 8+ the owner may
need to enable "Allow from this source" for DW before installation. Silent
installation is neither supported nor attempted.

Every production release must include a same-signature APK and manifest:
`applicationId`, monotonically increasing `versionCode`, `versionName`,
`minSdk`, `apkAsset`, `sha256`, and bounded release notes. See
[Android in-app updater contract](ANDROID_IN_APP_UPDATER.md).

There is currently no published Android release and no owner-controlled
production signing identity. Therefore the updater's check/download code can
be tested, but end-to-end in-place upgrade remains **BLOCKED** until the
signing identity and first signed release are authorized and available.
