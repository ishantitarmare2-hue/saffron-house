# Android releases

Push a stable version tag on a commit from `main` that contains the Android workflow. Use a higher version than the latest release. For example, after v1.4 run the following from an up-to-date checkout.

```sh
git tag v1.5
git push origin v1.5
```

Push the tag by itself and leave publication to Actions. Creating a release manually for the same tag can conflict with the automatic publication.

Use `vMAJOR.MINOR` or `vMAJOR.MINOR.PATCH` with no leading zeros. Minor and patch values must be below 1000. A missing patch is zero, so v1.5 and v1.5.0 represent the same build. Android version codes use major × 1,000,000 + minor × 1,000 + patch.

The workflow compiles the app with SDK 35, verifies the package, version and original signing certificate, then publishes the signed APK with a checksum and generated release notes. It calls **Sync Android APK and README** directly. This workflow also runs for published or edited releases. It checks the latest stable APK against the GitHub digest, original signing certificate, package ID and version. One commit updates the README and replaces the previous versioned Saffron House APK in `static/`. Older downloads remain available in Releases. If sync fails, rerun that workflow on main.

To test without publishing, open **Actions → Build and release Android APK → Run workflow** on main. This checks the build and signing steps without uploading the APK, creating a tag or changing the README. Select **Skip signing** for a compiler test before adding secrets.

## Signing configuration

The original repository needs two Actions secrets, `ANDROID_KEYSTORE_BASE64` (the base64-encoded original PKCS#12 file) and `ANDROID_KEYSTORE_PASSWORD` (its password). The key alias is `saffron`. Keep a private backup of both. Never commit signing material. Restrict write access to trusted maintainers because changes to workflows can access repository secrets.

With the GitHub CLI signed in as a repository administrator, run these PowerShell commands from the original project folder. They pass the values directly to GitHub CLI without printing them.

```powershell
[Convert]::ToBase64String([IO.File]::ReadAllBytes((Resolve-Path 'android-build/saffron.p12').Path)) | gh secret set ANDROID_KEYSTORE_BASE64 --repo ishantitarmare2-hue/saffron-house
Get-Content -Raw android-build/signing-password.txt | gh secret set ANDROID_KEYSTORE_PASSWORD --repo ishantitarmare2-hue/saffron-house
```
