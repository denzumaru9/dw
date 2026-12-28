# DW Android signed release procedure

Status: procedure prepared; no release signing identity or secret has been created, accessed, or configured.

## Security boundary

- The Android updater accepts only the DW release package and requires the candidate APK's package ID, versionCode, versionName, minSdk, SHA-256, and signing-certificate set to match the release manifest and the installed app.
- A debug APK is not a production updater target.
- Never commit a keystore, private key, key password, signing password, token, or credential to this repository, an issue, a pull request, or a build log.
- Do not generate a replacement signing identity for an existing production package. Android updates must preserve the installed signing identity.
- Creating or configuring a release signing identity, GitHub Actions secret, or production release is an Owner-controlled operation requiring separate explicit authorization.

## Prerequisites

1. Owner confirms the existing production application ID and release signing identity.
2. Owner confirms access to the existing signing keystore and its backup/recovery procedure.
3. Owner explicitly authorizes use of the signing identity for this release.
4. The final consolidated Android validation has passed and exactly one final APK artifact has been built.
5. The APK package ID, versionCode, versionName, minSdk, and SHA-256 have been independently recorded from the artifact.

## Release procedure

1. Build the release variant using the already-authorized signing identity in a protected signing environment. Do not print or echo secret values.
2. Verify the APK package ID is `id.dw.terminal`, and record the actual versionCode, versionName, minSdk, signer certificate SHA-256 set, and APK SHA-256.
3. Compare the signer certificate set to the currently installed production DW package. Stop if it differs; do not rotate or replace the signing identity as a workaround.
4. Create a GitHub Release only after the Owner authorizes publication. Attach the APK and a `dw-update.json` manifest with schema 1, applicationId, versionCode, versionName, apkAsset, sha256, minSdk, and bounded releaseNotes.
5. Confirm the manifest and APK are attached to the same published, non-draft, non-prerelease release. Confirm the asset names are unique and the APK URL uses an allowlisted GitHub HTTPS host.
6. On a device already running the signed production DW package, run the updater checks. It must reject mismatched package/version/minSdk/hash/signer data and expose Android's package installer only after every check passes.
7. Confirm Android displays the normal installer confirmation. DW must never silently install the APK.
8. Record the release tag, APK SHA-256, signer certificate digest set, manifest, and device result. Never include private key material or passwords in the evidence bundle.

## Rollback and failure handling

- If package ID, version, minSdk, hash, or signer validation fails, delete the staged APK and stop.
- If the signing identity is unavailable, do not create a new key and do not publish an update.
- If the installer rejects the package, retain the installed app and investigate the signed artifact; do not bypass Android's installer.
- A version rollback is not supported by the updater. Publish a higher versionCode containing the corrected build if rollback recovery is needed.
- Lost or invalidated signing keys are a release blocker requiring Owner decision; they are not a reason to weaken signer verification.

## Current state

No production signing key, secret, or release was touched. Signed updater end-to-end acceptance remains blocked until the Owner separately authorizes the existing signing identity and the final signed release. The debug APK used for Vivo Y16 Core acceptance is a different artifact and does not prove production updater readiness.
