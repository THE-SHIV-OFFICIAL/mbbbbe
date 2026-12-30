# BETA — MBBS Study App + Auto-Index Bot + Backend API

A complete, **free-for-all**, dark-mode **MBBS Study Ecosystem** with:
- **BETA Web/PWA & Android APK Wrapper** (English UI, glowing obsidian night theme, launch popup with `t.me/betabot_hub` & owner `t.me/sukoon_s`)
- **Split-Screen Lecture Player** (glowing HD video player on top + synchronized PDF/study notes below, quality selector, speed, download, fullscreen)
- **Complete 1st–4th Year MBBS Menu** with chapter-wise search & filtering
- **Dedicated Practicals Section** covering every MBBS subject & practical paper
- **Interactive 3D/4D Lab (Three.js)** with detailed procedural geometry, PBR textures, planar reflections, emissive bloom, ACESFilmic color grading, 1-finger rotate, 2-finger pinch-zoom, internal X-ray reveal, and animated organs
- **Student Profile** (Name, Year, Course: MBBS / BDS / BAMS / BHMS / BSc Nursing / Pharmacy / Other)
- **Telegram Bot + Userbot Auto-Indexer** that listens to a Telegram channel and automatically categorizes & pushes videos, photos, and PDF notes into the API chapter-wise
- **Production Pipeline** (`pipeline/`) integrating **FFmpeg**, **Whisper**, **Earshot**, **Remotion**, **Openverse**, **MotionMaxxing**, and **Shotcraft** presets

---

## Quick Local Run

```bash
pip install -r requirements.txt
cp .env.example .env
# Start API + BETA Web App
uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
```
Open `http://localhost:8000` for the BETA App and `http://localhost:8000/docs` for the interactive API docs.

---

## Hosting Guides

### 1. Railway
1. Push this folder to a GitHub repository.
2. Create a new project on Railway -> **Deploy from GitHub Repo**.
3. `railway.json` and `Dockerfile` are auto-detected.
4. Add environment variables from `.env.example` (especially `API_SECRET_KEY`, `BOT_TOKEN`, `API_ID`, `API_HASH`, `SOURCE_CHANNEL_ID`).
5. Optional: Add a second service using the same repo with start command: `python -m bot.userbot` (for real-time channel auto-indexing).

### 2. VPS (Ubuntu / Docker Compose)
```bash
cp .env.example .env
nano .env   # Fill in your Telegram keys & API_SECRET_KEY
docker compose up -d --build
```
The API + Web App runs on port `8000`. Put Nginx/Caddy in front for HTTPS.

### 3. Vercel
1. Connect your GitHub repo to Vercel.
2. `vercel.json` routes `/api/*` to the FastAPI serverless handler (`api/main.py`) and serves `app/` as the static frontend.
3. Set `DATABASE_URL` to a hosted PostgreSQL database (Neon / Supabase / Railway Postgres) for persistent storage on Vercel.

### 4. Heroku
1. Click **Deploy to Heroku** or run:
```bash
heroku create beta-mbbs-api
heroku config:set API_SECRET_KEY=your_strong_secret BOT_TOKEN=... OWNER_ID=...
git push heroku main
```
`Procfile` defines both `web` (FastAPI) and `worker` (Telegram Bot + Userbot).

---

## Telegram Auto-Index Bot & Userbot Setup
1. Set `BOT_TOKEN` (from `@BotFather`), `API_ID`, `API_HASH` (from `my.telegram.org`), and `SESSION_STRING` (Pyrogram session string).
2. Add your source channel ID to `SOURCE_CHANNEL_ID` (e.g., `-1001234567890`).
3. Start the bot (`python -m bot.bot`) and userbot (`python -m bot.userbot`).
4. Any video, PDF, or photo posted in the source channel is automatically parsed for **Year / Subject / Chapter** and indexed into `POST /api/index`.
5. Use `/index 500` in the bot (Owner only) to backfill the latest 500 messages from the channel.

---

## Building the Android APK
1. Open `android/` in **Android Studio**.
2. Set `APP_URL` in `android/app/src/main/java/com/betamedical/app/MainActivity.java` to your deployed domain (or leave bundled `file:///android_asset/index.html` for offline-first 3D lab).
3. Run **Build -> Build Bundle(s) / APK(s) -> Build APK(s)**, or push to GitHub to run `.github/workflows/build-apk.yml`.

---

## Support & Owner
- Support Channel: [t.me/betabot_hub](https://t.me/betabot_hub)
- Owner: [t.me/sukoon_s](https://t.me/sukoon_s)
