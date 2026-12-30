# Building the BETA Android APK

1. Open this `android/` directory in **Android Studio (Koala or newer)**.
2. In `app/src/main/java/com/betamedical/app/MainActivity.java`:
   - Set `APP_URL` to your deployed backend URL (e.g. `https://your-domain.com`).
   - Or copy `../app/index.html` into `app/src/main/assets/index.html` and set `APP_URL = "file:///android_asset/index.html"` for an offline-capable APK.
3. Click **Build → Build Bundle(s) / APK(s) → Build APK(s)**.
4. Or push to GitHub to trigger `.github/workflows/build-apk.yml`, which outputs `app-debug.apk` as an artifact automatically.
