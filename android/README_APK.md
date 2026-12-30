# BETA Android 2.6.0

The website serves the signed preview at `/download/android.apk`. The preview is for testing. It installs alongside earlier previews with independent storage. It is signed with a temporary key. Production distribution requires your own stable signing key. An existing install signed with another key cannot be upgraded in place.

Run `python prepare_assets.py` from the project root before opening this directory in Android Studio. It verifies the split APK and restores six GLBs. Gradle uses the shared web app in `../app`. The APK serves assets locally over a WebView origin and contacts the API configured in `app/index.html` for lectures, profiles and saved quiz history. Do not set APP_URL to an external domain.

Use JDK 17, Gradle 8.7 and Android SDK 34. Run `gradle :app:assembleDebug` in this directory for local testing. For a production build choose Generate Signed Bundle / APK in Android Studio. Keep signing keys outside Git.

To publish a new signed build, increment versionCode and CURRENT_APK_CODE, build the APK, replace the files in downloads/parts in numeric order (6,000,000 bytes per part), update APK_SHA256 in prepare_assets.py and remove the generated downloads/BETA.apk before testing a clean restore. Update APP_VERSION_CODE and APP_VERSION_NAME on the server. Alternatively set APP_UPDATE_URL to a trusted HTTPS .apk URL.
