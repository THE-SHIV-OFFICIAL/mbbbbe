# BETA — MBBS Study App + Auto-Index Bot + Backend API

A complete, **free-for-all**, dark-mode **MBBS Study Ecosystem** with:
- **BETA Web/PWA & Android APK Wrapper** (English UI, glowing obsidian night theme, launch popup with `t.me/betabot_hub` & owner `t.me/sukoon_s`)
- **Split-Screen Lecture Player** (glowing HD video player on top + synchronized PDF/study notes below, quality selector, speed, download, fullscreen)
- **Complete 1st–4th Year MBBS Menu** with chapter-wise search & filtering
- **Dedicated Practicals Section** covering every MBBS subject & practical paper
- **Anatomy atlas** with eight AI-generated orientation illustrations, plus six rotatable Human Reference Atlas models with selectable structures and cross sections. Stomach and bacterial cell are interactive schematic teaching models. The lab opens in 3D with numbered landmarks, searchable names, study colors, and isolation. When WebGL is unavailable a static preview retains the matching color key. The bone tab pairs a femur illustration with a 3D pelvis. These are learning aids, not diagnostic images.
- **Student Profile** (Name, Year, Course: MBBS / BDS / BAMS / BHMS / BSc Nursing / Pharmacy / Other)
- **Telegram Bot + Userbot Auto-Indexer** that listens to a Telegram channel and automatically categorizes & pushes videos, photos, and PDF notes into the API chapter-wise
- **Production Pipeline** (`pipeline/`) integrating **FFmpeg**, **Whisper**, **Earshot**, **Remotion**, **Openverse**, **MotionMaxxing**, and **Shotcraft** presets

---

## MongoDB media storage

Use a private Railway variable named `MONGO_URI` with a MongoDB connection string and set `MONGO_DB_NAME=MBBS`. Use a database user with read/write access to MBBS. Keep credentials out of Git, Android assets and client JS. Separate bot and API services need matching Mongo settings, a shared random `API_SECRET_KEY`, and the same `OWNER_ID` and `STREAM_CHANNEL_IDS`. The unified Railway launcher shares its environment automatically.

1. Check free storage and transfer allowance before archiving large channels. Full files consume approximately their total size plus database overhead. Only publish content you have permission to share. For private channels explicitly approved for public playback, set `STREAM_CHANNEL_IDS` to the comma-separated numeric IDs. Protected posts are excluded from copying.
2. Run `/manualindex <channel_id> 0` to include older posts. Repeating the scan queues missing copies even when the SQL catalog already contains the post. The API saves the post in `MBBS.media_items` and updates the SQL search cache. On startup MongoDB repopulates missing entries. MongoDB failure returns an error during indexing when configured.
3. The userbot copies supported attachments in the background into `media.files` and `media.chunks` using GridFS. The owner bot processes explicit `/upload` requests. A completed scan counts catalog entries. Run `/archive` to see actual file counts or call `GET /api/archive/status` with the X-API-Key header. Check permissions or capacity for blocked or failed items before rescanning.
4. Existing web and Android players stream ready copies via the API with HTTP byte ranges. During copying the embedded Telegram client can serve authorized channel posts. Published copies persist independently of the original Telegram post. Removing a private channel from the allowlist blocks playback of its private copies.

For integration tests run a disposable local MongoDB server on 127.0.0.1 port 27037 and run `BETA_TEST_MONGO=1 python -m pytest -q tests`. The test creates and removes its own random test database.

## Quick Local Run

```bash
pip install -r requirements.txt
python prepare_assets.py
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
5. The unified launcher starts the indexing client for streaming. Use a single Railway replica.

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
5. Set OWNER_ID. Use `/manualindex -1001234567890 0` for the whole channel or add start and end IDs. The userbot account needs access to the channel. The website plays eligible channel videos inline. See Website playback below.
6. In unified mode the workers call localhost. For separate services set RUN_BOTS_IN_WEB=false, share a strong API_SECRET_KEY and set INTERNAL_API_URL to the reachable API origin. Use a persistent database or mount /app/data before relying on history across deployments. Run a single index worker.

---

## Android and anatomy assets

See [Android build and preview signing](android/README_APK.md). Start with `python start.py`. The home page download button serves the bundled preview. Run `python -m pytest tests` after installing pytest and restoring assets.

The models are Human Reference Atlas v1.2, HuBMAP, CC BY 4.0. The viewer changes display colors and clipping. See [asset paths, DOIs and checksums](app/assets/models.json) and [credits](ATLAS.md). Three.js r128 is vendored with its MIT license.

## Support & Owner
- Support Channel: [t.me/betabot_hub](https://t.me/betabot_hub)
- Owner: [t.me/sukoon_s](https://t.me/sukoon_s)

## Website playback

Use `python start.py` with one web worker, RUN_BOTS_IN_WEB=true, API_ID, API_HASH and SESSION_STRING. The API and indexer share one Pyrogram client. Do not run another userbot with the same session. In split deployments the web service needs its own authorized session and BETA_EMBED_INDEXER=1. Do not run two manual pollers against the same queue.

Check `/api/health` for `telegram_stream_ready`. The API serves indexed Telegram attachments at `/api/stream/{item_id}` with GET, HEAD and single byte ranges. Existing indexed rows retain their Telegram references. Set PUBLIC_APP_URL to the external HTTPS origin for a custom domain. Browser playback depends on the container and codec. H.264/AAC MP4 is a useful export format. No transcoding is performed.

Only index content you have permission to share. Public indexed channel posts are available to site visitors. Private channels are excluded unless their numeric IDs are explicitly listed in STREAM_CHANNEL_IDS (comma-separated). Adding a private channel makes its indexed attachments public to all site visitors. Protected posts and direct messages are excluded. The demo rows are sample files, not medical lessons.

### Copy approved posts before indexing

Set ARCHIVE_CHANNEL privately on Railway to the destination channel ID, @username, or invite link. The userbot account must be a member with permission to post. Set STREAM_CHANNEL_IDS to the approved numeric source IDs. A private invite is resolved without joining automatically. Protected posts and the destination itself are skipped.

For new posts and /manualindex scans, BETA sends a silent copy first. It stores the receipt in MBBS.channel_transfers, uses the original post as the unique catalog key, and reads the copy for GridFS. If the API call fails, rescan to reuse the receipt. A pending receipt after an uncertain send stops the scan for review to avoid duplicates. An already archived file keeps its existing GridFS copy.

Use one dedicated Telegram login for this userbot. Set SESSION_STRING only in private deployment variables. If Telegram invalidates the login, generate a new one locally and replace the variable. A MongoDB lease coordinates BETA workers sharing this database. Other apps must use separate sessions. The existing archive can still serve saved files when the Telegram login expires.
