# BETA Android 2.9.0

The website serves the signed preview at `/download/android.apk`. The preview is for testing. 2.9 uses the same application ID and signing certificate as 2.8, and installs separately from 2.7 and older. Retain the 2.8 keystore outside the repository for future releases. Production distribution requires your own stable signing key. An existing install signed with another key cannot be upgraded in place.

Run `python prepare_assets.py` from the project root before opening this directory in Android Studio. It verifies the split APK and restores six GLBs. Gradle uses the shared web app in `../app`. The APK serves assets locally over a WebView origin and contacts the API configured in `app/index.html` for lectures, profiles and saved quiz history. Do not set APP_URL to an external domain.

Use JDK 17, Gradle 8.7 and Android SDK 34. Run `gradle :app:assembleDebug` in this directory for local testing. For a production build choose Generate Signed Bundle / APK in Android Studio. Keep signing keys outside Git.

The 2.7 preview reuses the compiled wrapper and models from 2.6. The manifest, bundled player and service worker were updated before signing. downloads/preview27.json interleaves base64 literals and [offset, length] references to the base APK in downloads/parts. prepare_assets.py verifies both SHA-256 hashes before installing the result.

For a new standalone release build, increment versionCode and CURRENT_APK_CODE, replace downloads/parts with the new APK split in numeric order, remove the apply_preview step and update APK_SHA256, APP_VERSION_CODE and APP_VERSION_NAME. Remove generated downloads/BETA.apk and verify a clean restore before shipping. Alternatively set APP_UPDATE_URL to a trusted HTTPS .apk URL.
The 2.8 preview applies downloads/preview28.json to the verified 2.7 package. The web build extracts the pinned PDF.js modules, license and channel catalog from this signed APK.
The signed 2.9 update is reconstructed with preview29.json from the verified 2.8 build.
