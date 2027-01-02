import os
import asyncio
import logging
from fastapi import Request
from api import mongo_sync
from api.stream import indexed_post, stream_post, telegram_link
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError
import random
import re
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, Depends, HTTPException, Header, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, StreamingResponse
import httpx
from pydantic import BaseModel, Field
from sqlalchemy import or_, func
from sqlalchemy.orm import Session

from api.database import Base, engine, get_db, SessionLocal
from api.models import (
    MediaItem, PracticalItem, UserProfile, IndexedChannel,
    QuizQuestion, QuizAttempt, AppNotification, IndexJob
)
from api.seed_data import CURRICULUM, PRACTICALS_SEED, DEMO_MEDIA_SEED
from api.quiz_seed import QUIZ_SEED
from api.openverse_client import search_openverse

API_SECRET_KEY = os.getenv("API_SECRET_KEY", "change-this-to-a-long-random-secret")
ROOT_DIR = Path(__file__).resolve().parent.parent
APP_DIR = ROOT_DIR / "app"

app = FastAPI(
    title="BETA MBBS Study API",
    description="Backend API for BETA MBBS Study App, Auto-Index Bot, /upload & /broadcast, Online MCQ Tests, Practicals & 3D Lab.",
    version="2.9.0",
)

app.mount("/static/assets", StaticFiles(directory=APP_DIR / "assets"), name="assets")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Retry-After", "Content-Range", "Accept-Ranges"],
)


def init_db_and_seed():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(PracticalItem).count() == 0:
            for year, subject, paper_name, title, model_key, summary, viva, tools in PRACTICALS_SEED:
                db.add(PracticalItem(
                    year=year, subject=subject, paper_name=paper_name, title=title,
                    model_3d_key=model_key, summary=summary, viva_notes=viva, reagents_or_tools=tools,
                ))
        if db.query(MediaItem).count() == 0:
            for idx, item in enumerate(DEMO_MEDIA_SEED, start=1):
                db.add(MediaItem(**item, tg_channel_id="seed", tg_message_id=idx))
        if db.query(QuizQuestion).count() == 0:
            for y, subj, chap, diff, q, oa, ob, oc, od, cidx, expl in QUIZ_SEED:
                db.add(QuizQuestion(
                    year=y, subject=subj, chapter=chap, difficulty=diff,
                    question=q, option_a=oa, option_b=ob, option_c=oc, option_d=od,
                    correct_index=cidx, explanation=expl,
                ))
        if db.query(AppNotification).count() == 0:
            db.add(AppNotification(
                title="Welcome to BETA v2.2",
                message="Free for All! New Online MCQ Tests (Easy/Medium/Hard), Offline Downloads & 3D Lab are live.",
                notif_type="broadcast",
            ))
        db.commit()
    finally:
        db.close()


@app.on_event("startup")
async def on_startup():
    init_db_and_seed()
    if mongo_sync.configured():
        app.state.mongo_ready = False
        app.state.restore = asyncio.create_task(restore_mongo())


async def restore_mongo():
    while True:
        try:
            await asyncio.to_thread(mongo_sync.restore_catalog, SessionLocal, IndexPayload, MediaItem)
            app.state.mongo_ready = True
            print("[ARCHIVE] MongoDB catalog connected and restored", flush=True)
            await asyncio.to_thread(mongo_sync.log_capacity)
            return
        except Exception as exc:
            logging.warning("Mongo catalog unavailable (%s), retrying", type(exc).__name__)
            await asyncio.sleep(30)


async def embedded_indexer():
    # Pyrogram and the HTTP streams must share an event loop and session.
    from bot.userbot import userbot, warm_dialogs, poll_manual_jobs
    from bot.session_guard import single_session, INVALID_SESSION, SESSION_HELP
    while True:
        try:
            async with single_session(), userbot:
                try:
                    await warm_dialogs()
                    app.state.telegram = userbot
                    await poll_manual_jobs()
                finally:
                    app.state.telegram = None
        except INVALID_SESSION:
            app.state.session_invalid = True
            logging.error(SESSION_HELP)
            return
        except Exception as error:
            logging.error("Telegram unavailable (%s code=%s quota=%s), retrying",
                          type(error).__name__, getattr(error, "code", None),
                          "quota" in str(error).lower())
            await asyncio.sleep(max(60, getattr(error, "value", 0) or 0)
                                if type(error).__name__ == "FloodWait" else 60)


def indexer_exit(task):
    if not task.cancelled() and task.exception():
        logging.error("Telegram worker stopped (%s)", type(task.exception()).__name__)


@app.on_event("startup")
async def start_indexer():
    if os.getenv("BETA_EMBED_INDEXER") == "1":
        if not all(os.getenv(k, "").strip() for k in ("API_ID", "API_HASH", "SESSION_STRING")):
            logging.error("Missing Telegram settings. Streaming disabled.")
            return
        app.state.indexer = asyncio.create_task(embedded_indexer())
        app.state.indexer.add_done_callback(indexer_exit)


@app.on_event("shutdown")
async def stop_indexer():
    restore = getattr(app.state, "restore", None)
    if restore and not restore.done():
        restore.cancel()
        await asyncio.gather(restore, return_exceptions=True)
    task = getattr(app.state, "indexer", None)
    if task:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


# ── Schemas ───────────────────────────────────────────────────────────────────

class IndexPayload(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: str = ""
    media_type: str = Field(..., pattern="^(video|pdf|photo)$")
    year: int = Field(..., ge=1, le=4)
    subject: str = Field(..., min_length=1, max_length=100)
    chapter: str = Field(..., min_length=1, max_length=160)
    file_url: str = Field(..., min_length=1)
    notes_pdf_url: str = ""
    subtitle_vtt_url: str = ""
    thumbnail_url: str = ""
    quality_options: str = "360p,480p,720p,1080p"
    duration_sec: int = 0
    file_size_mb: str = ""
    tg_channel_id: str = ""
    tg_message_id: Optional[int] = None
    tg_file_id: str = ""
    source: str = "telegram_userbot"
    relay_channel: Optional[str] = Field(None, pattern=r"^-100[0-9]{5,16}$")
    relay_post: Optional[int] = Field(None, gt=0)


class ProfilePayload(BaseModel):
    device_id: str = Field(..., min_length=3, max_length=120)
    full_name: str = Field("Future Doctor", min_length=1, max_length=120)
    course: str = Field("MBBS", min_length=2, max_length=40)
    year: str = Field("1st Year", min_length=1, max_length=32)
    theme_mode: str = Field("dark", pattern="^(dark|night|light)$")


class ChannelPayload(BaseModel):
    channel_id: str
    title: str = ""
    default_year: int = Field(1, ge=1, le=4)
    default_subject: str = "Anatomy"


class BroadcastPayload(BaseModel):
    title: str = "BETA Announcement"
    message: str = Field(..., min_length=1, max_length=1000)
    notif_type: str = "broadcast"
    action_url: str = ""


class QuizSubmitPayload(BaseModel):
    device_id: str
    year: int = Field(..., ge=1, le=4)
    subject: str
    chapter: str = "FULL SUBJECT"
    difficulty: str = "medium"
    score: int = Field(..., ge=0)
    total: int = Field(..., ge=1)


def verify_api_key(x_api_key: Optional[str] = Header(default=None)):
    if not API_SECRET_KEY or API_SECRET_KEY == "change-this-to-a-long-random-secret":
        raise HTTPException(503, "Configure API_SECRET_KEY")
    if x_api_key != API_SECRET_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")


# ── Health & Stats ────────────────────────────────────────────────────────────

@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    return {
        "status": "ok",
        "mongo_catalog_loaded": getattr(app.state, "mongo_ready", False),
        "telegram_stream_ready": getattr(app.state, "telegram", None) is not None,
        "app": os.getenv("APP_NAME", "BETA"),
        "free_for_all": True,
        "support_channel": os.getenv("SUPPORT_CHANNEL_URL", "https://t.me/betabot_hub"),
        "owner": os.getenv("OWNER_URL", "https://t.me/sukoon_s"),
        "total_media": db.query(func.count(MediaItem.id)).filter(MediaItem.source != "seed_demo").scalar() or 0,
        "total_practicals": db.query(func.count(PracticalItem.id)).scalar() or 0,
        "total_mcqs": db.query(func.count(QuizQuestion.id)).scalar() or 0,
    }


@app.get("/api/stats")
def stats(db: Session = Depends(get_db)):
    by_year = {str(y): db.query(func.count(MediaItem.id)).filter(MediaItem.source != "seed_demo").filter(MediaItem.year == y).scalar() or 0 for y in (1, 2, 3, 4)}
    return {
        "total_videos": db.query(func.count(MediaItem.id)).filter(MediaItem.source != "seed_demo").filter(MediaItem.media_type == "video").scalar() or 0,
        "total_pdfs": db.query(func.count(MediaItem.id)).filter(MediaItem.source != "seed_demo").filter(MediaItem.media_type == "pdf").scalar() or 0,
        "total_photos": db.query(func.count(MediaItem.id)).filter(MediaItem.source != "seed_demo").filter(MediaItem.media_type == "photo").scalar() or 0,
        "total_practicals": db.query(func.count(PracticalItem.id)).scalar() or 0,
        "total_mcqs": db.query(func.count(QuizQuestion.id)).scalar() or 0,
        "total_users": db.query(func.count(UserProfile.id)).scalar() or 0,
        "by_year": by_year,
    }


@app.get("/api/curriculum")
def get_curriculum():
    return CURRICULUM


# ── Media Catalog ─────────────────────────────────────────────────────────────

@app.get("/api/media")
def list_media(
    request: Request,
    year: Optional[int] = Query(None, ge=1, le=4),
    subject: Optional[str] = None,
    chapter: Optional[str] = None,
    media_type: Optional[str] = None,
    q: Optional[str] = None,
    after_id: Optional[int] = Query(None, ge=0),
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    query = db.query(MediaItem).filter(MediaItem.source != "seed_demo")
    if year is not None:
        query = query.filter(MediaItem.year == year)
    if subject:
        query = query.filter(MediaItem.subject.ilike(f"%{subject}%"))
    if chapter:
        query = query.filter(MediaItem.chapter.ilike(f"%{chapter}%"))
    if media_type:
        query = query.filter(MediaItem.media_type == media_type)
    if q:
        term = re.sub("hametology|haematology", "hematology", q.strip(), flags=re.I)
        variants = {re.sub("hematology", spelling, term, flags=re.I)
                    for spelling in ("hematology", "haematology", "hametology")}
        fields = (MediaItem.title, MediaItem.subject, MediaItem.chapter, MediaItem.description)
        query = query.filter(or_(*(field.icontains(value, autoescape=True)
                                   for value in variants for field in fields)))
    def _nat_key(s):
        return [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', str(s or ''))]
    if after_id is not None:
        # The year view merges these bounded pages and sorts the complete list.
        items = query.filter(MediaItem.id > after_id).order_by(MediaItem.id).limit(limit).all()
    else:
        # Keep the existing ordered pagination contract for older app versions.
        keys = query.with_entities(MediaItem.id, MediaItem.year, MediaItem.subject,
                                   MediaItem.chapter, MediaItem.title, MediaItem.tg_message_id).all()
        keys.sort(key=lambda i: (i.year, _nat_key(i.subject), _nat_key(i.chapter),
                                 _nat_key(i.title), i.tg_message_id or 0, i.id))
        ids = [i.id for i in keys[offset:offset + limit]]
        page = {i.id: i for i in query.filter(MediaItem.id.in_(ids)).all()}
        items = [page[i] for i in ids if i in page]
    # Absolute URLs also work in existing Android WebViews with a local origin.
    domain = os.getenv("RAILWAY_PUBLIC_DOMAIN")
    origin = (os.getenv("PUBLIC_APP_URL") or (f"https://{domain}" if domain else None)
              or os.getenv("API_BASE_URL") or str(request.base_url)).rstrip("/")
    def stored(row):
        return bool(indexed_post(row) or (mongo_sync.configured() and row.source == "bot_upload"
                    and row.tg_message_id and telegram_link(row.file_url)))
    def playable(row):
        return f"{origin}/api/stream/{row.id}" if stored(row) else row.file_url

    return [
        {
            "id": i.id, "title": i.title, "description": i.description, "media_type": i.media_type,
            "year": i.year, "subject": i.subject, "chapter": i.chapter, "file_url": playable(i), "telegram_post": stored(i), "demo": i.source == "seed_demo",
            "notes_pdf_url": playable(i) if i.media_type == "pdf" and stored(i) else i.notes_pdf_url, "quality_options": i.quality_options.split(",") if i.quality_options else ["720p"],
            "duration_sec": i.duration_sec, "file_size_mb": i.file_size_mb, "views": i.views, "downloads": i.downloads,
        }
        for i in items
    ]


@app.post("/api/media/{item_id}/track")
def track_media(item_id: int, action: str = Query("view", pattern="^(view|download)$"), db: Session = Depends(get_db)):
    item = db.query(MediaItem).filter(MediaItem.id == item_id).first()
    if not item or item.source == "seed_demo":
        raise HTTPException(status_code=404, detail="Media item not found")
    if action == "download":
        item.downloads = (item.downloads or 0) + 1
    else:
        item.views = (item.views or 0) + 1
    db.commit()
    return {"id": item.id, "views": item.views, "downloads": item.downloads}


# ── Auto-Index & Direct /upload + Auto Notification ───────────────────────────

@app.post("/api/index", dependencies=[Depends(verify_api_key)])
def auto_index_media(payload: IndexPayload, db: Session = Depends(get_db)):
    try:
        saved = mongo_sync.save_index(payload.model_dump())
    except Exception as exc:
        logging.warning("Mongo write unavailable (%s)", type(exc).__name__)
        raise HTTPException(503, "MongoDB catalog unavailable", headers={"Retry-After": "5"}) from None
    if payload.tg_channel_id and payload.tg_message_id is not None:
        existing = db.query(MediaItem).filter(
            MediaItem.tg_channel_id == payload.tg_channel_id,
            MediaItem.tg_message_id == payload.tg_message_id,
        ).first()
        if existing:
            return {"mongo": saved, "status": "duplicate_skipped", "id": existing.id, "title": existing.title}

    record = MediaItem(**payload.model_dump(exclude={"relay_channel", "relay_post"}))
    db.add(record)
    # Notify all app users when new notes/lectures are uploaded!
    label = "PDF Notes" if payload.media_type == "pdf" else ("Video Lecture" if payload.media_type == "video" else "Diagram")
    db.add(AppNotification(
        title=f"New {label}: {payload.subject} (Year {payload.year})",
        message=f"{payload.title} — Chapter: {payload.chapter}. Open the Years tab to check & download.",
        notif_type="upload",
        action_url=payload.file_url,
    ))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.query(MediaItem).filter_by(tg_channel_id=payload.tg_channel_id,
                                                 tg_message_id=payload.tg_message_id).first()
        if existing:
            return {"mongo": saved, "status": "duplicate_skipped", "id": existing.id}
        raise
    db.refresh(record)
    return {"mongo": saved, "status": "indexed_and_notified", "id": record.id, "year": record.year, "subject": record.subject, "chapter": record.chapter}


# ── Broadcast & App Notifications ─────────────────────────────────────────────

@app.post("/api/broadcast", dependencies=[Depends(verify_api_key)])
def create_broadcast(payload: BroadcastPayload, db: Session = Depends(get_db)):
    notif = AppNotification(
        title=payload.title,
        message=payload.message,
        notif_type=payload.notif_type,
        action_url=payload.action_url,
    )
    db.add(notif)
    db.commit()
    db.refresh(notif)
    return {"status": "broadcast_sent", "id": notif.id}


@app.get("/api/notifications")
def get_notifications(limit: int = Query(20, ge=1, le=50), db: Session = Depends(get_db)):
    rows = db.query(AppNotification).order_by(AppNotification.created_at.desc()).limit(limit).all()
    return [
        {
            "id": r.id, "title": r.title, "message": r.message, "notif_type": r.notif_type,
            "action_url": r.action_url, "created_at": r.created_at.isoformat() if r.created_at else "",
        }
        for r in rows
    ]


# ── Online MCQ Practice Tests & Improvement Tracking ──────────────────────────

@app.get("/api/quiz/questions")
def get_quiz_questions(
    year: int = Query(..., ge=1, le=4),
    subject: Optional[str] = None,
    chapter: Optional[str] = None,
    difficulty: Optional[str] = Query(None, pattern="^(easy|medium|hard|all)$"),
    full_subject: bool = False,
    exclude_ids: str = "",
    limit: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
):
    query = db.query(QuizQuestion).filter(QuizQuestion.year == year)
    if subject and subject != "All":
        query = query.filter(QuizQuestion.subject.ilike(subject))
    if not full_subject and chapter and chapter != "All":
        query = query.filter(QuizQuestion.chapter.ilike(f"%{chapter}%"))
    if difficulty and difficulty != "all":
        query = query.filter(QuizQuestion.difficulty == difficulty)

    excluded = [int(x) for x in exclude_ids.split(",") if x.strip().isdigit()]
    if excluded:
        unseen = query.filter(~QuizQuestion.id.in_(excluded)).all()
        rows = unseen if unseen else query.all()
    else:
        rows = query.all()

    random.shuffle(rows)
    selected = rows[:limit]
    return [
        {
            "id": r.id, "year": r.year, "subject": r.subject, "chapter": r.chapter,
            "difficulty": r.difficulty, "question": r.question,
            "options": [r.option_a, r.option_b, r.option_c, r.option_d],
            "correct_index": r.correct_index, "explanation": r.explanation,
        }
        for r in selected
    ]


@app.post("/api/quiz/submit")
def submit_quiz(payload: QuizSubmitPayload, db: Session = Depends(get_db)):
    if payload.score > payload.total:
        raise HTTPException(422, "Score exceeds total")
    pct = round((payload.score / max(1, payload.total)) * 100, 1)
    prev = db.query(QuizAttempt).filter(
        QuizAttempt.device_id == payload.device_id,
        QuizAttempt.year == payload.year,
        QuizAttempt.subject == payload.subject,
        QuizAttempt.chapter == payload.chapter,
        QuizAttempt.difficulty == payload.difficulty,
    ).order_by(QuizAttempt.created_at.desc()).first()

    improvement = round(pct - prev.percentage, 1) if prev else 0.0
    attempt = QuizAttempt(
        device_id=payload.device_id, year=payload.year, subject=payload.subject,
        chapter=payload.chapter, difficulty=payload.difficulty,
        score=payload.score, total=payload.total, percentage=pct, improvement_pct=improvement,
    )
    db.add(attempt)
    db.commit()
    return {
        "score": payload.score, "total": payload.total, "percentage": pct,
        "previous_pct": prev.percentage if prev else None,
        "improvement_pct": improvement,
    }


@app.get("/api/quiz/history/{device_id}")
def quiz_history(device_id: str, db: Session = Depends(get_db)):
    rows = db.query(QuizAttempt).filter(QuizAttempt.device_id == device_id).order_by(QuizAttempt.created_at.desc()).limit(25).all()
    return [
        {
            "id": r.id, "year": r.year, "subject": r.subject, "chapter": r.chapter,
            "difficulty": r.difficulty, "score": r.score, "total": r.total,
            "percentage": r.percentage, "improvement_pct": r.improvement_pct,
            "created_at": r.created_at.isoformat() if r.created_at else "",
        }
        for r in rows
    ]


# ── Channels, Practicals, Profile, Openverse ──────────────────────────────────

@app.post("/api/channels", dependencies=[Depends(verify_api_key)])
def upsert_channel(payload: ChannelPayload, db: Session = Depends(get_db)):
    existing = db.query(IndexedChannel).filter(IndexedChannel.channel_id == payload.channel_id).first()
    if existing:
        existing.title = payload.title or existing.title
        existing.default_year = payload.default_year
        existing.default_subject = payload.default_subject
        existing.active = True
        db.commit()
        return {"status": "updated", "channel_id": existing.channel_id}
    db.add(IndexedChannel(**payload.model_dump()))
    db.commit()
    return {"status": "added", "channel_id": payload.channel_id}


@app.get("/api/practicals")
def list_practicals(year: Optional[int] = Query(None, ge=1, le=4), db: Session = Depends(get_db)):
    q = db.query(PracticalItem)
    if year is not None:
        q = q.filter(PracticalItem.year == year)
    return [
        {
            "id": p.id, "year": p.year, "subject": p.subject, "paper_name": p.paper_name,
            "title": p.title, "model_3d_key": p.model_3d_key, "summary": p.summary,
            "viva_notes": p.viva_notes, "reagents_or_tools": p.reagents_or_tools,
        }
        for p in q.order_by(PracticalItem.year.asc(), PracticalItem.subject.asc()).all()
    ]


@app.post("/api/profile")
def save_profile(payload: ProfilePayload, db: Session = Depends(get_db)):
    p = db.query(UserProfile).filter(UserProfile.device_id == payload.device_id).first()
    if p:
        p.full_name, p.course, p.year, p.theme_mode = payload.full_name, payload.course, payload.year, payload.theme_mode
    else:
        p = UserProfile(**payload.model_dump())
        db.add(p)
    db.commit()
    return payload.model_dump()


@app.get("/api/profile/{device_id}")
def get_profile(device_id: str, db: Session = Depends(get_db)):
    p = db.query(UserProfile).filter(UserProfile.device_id == device_id).first()
    if not p:
        return {"device_id": device_id, "full_name": "Future Doctor", "course": "MBBS", "year": "1st Year", "theme_mode": "dark"}
    return {"device_id": p.device_id, "full_name": p.full_name, "course": p.course, "year": p.year, "theme_mode": p.theme_mode}


@app.get("/api/openverse/search")
async def openverse_search(q: str = Query(..., min_length=2), limit: int = Query(8, ge=1, le=20)):
    return await search_openverse(q, page_size=limit)



@app.get("/download/android.apk")
def android_download():
    configured = os.getenv("APP_UPDATE_URL", "").strip()
    if (configured.startswith("https://") and configured.split("?")[0].lower().endswith(".apk")
            and not configured.split("?")[0].endswith("/download/android.apk")):
        return RedirectResponse(configured, status_code=302)
    local = ROOT_DIR / "downloads/BETA.apk"
    if not local.is_file():
        raise HTTPException(503, "APK unavailable. Run prepare_assets.py on the server.")
    return FileResponse(local, filename="BETA-2.9.0.apk", headers={"Cache-Control":"no-store"}, media_type="application/vnd.android.package-archive")


@app.get("/api/app-version")
def get_app_version():
    """Remote APK & Web App version manifest for auto-update checks."""
    return {
        "app_name": os.getenv("APP_NAME", "BETA"),
        "version_code": int(os.getenv("APP_VERSION_CODE", "8")),
        "version_name": os.getenv("APP_VERSION_NAME", "2.9.0"),
        "force_update": os.getenv("APP_FORCE_UPDATE", "false").lower() == "true",
        "apk_url": "/download/android.apk",
        "release_notes": os.getenv("APP_RELEASE_NOTES", "Subject and chapter filters with numbered lectures. Updates BETA 2.8 in place. Earlier previews install separately. Keep your old app for offline files."),
    }


class IndexJobPayload(BaseModel):
    channel_id: str
    start_msg_id: int = Field(0, ge=0, le=2147483647)
    end_msg_id: int = Field(0, ge=0, le=2147483647)


@app.post("/api/index-jobs", dependencies=[Depends(verify_api_key)])
def create_index_job(payload: IndexJobPayload, db: Session = Depends(get_db)):
    if getattr(app.state, "session_invalid", False):
        raise HTTPException(409, "Telegram session invalid. Replace SESSION_STRING in Railway and redeploy.")
    if not re.fullmatch(r"-?\d{1,18}|@?[a-zA-Z][a-zA-Z0-9_]{3,31}", payload.channel_id):
        raise HTTPException(422, "Invalid channel ID or username")
    if payload.end_msg_id and payload.start_msg_id > payload.end_msg_id:
        raise HTTPException(422, "End ID precedes start ID")
    queued = db.query(IndexJob).filter_by(**payload.model_dump()).filter(
        IndexJob.status.in_(["pending", "running"])).first()
    if queued:
        return {"status": queued.status, "job_id": queued.id, "channel_id": queued.channel_id,
                "start_msg_id": queued.start_msg_id}
    job = IndexJob(channel_id=str(payload.channel_id), start_msg_id=max(0, payload.start_msg_id), end_msg_id=max(0, payload.end_msg_id))
    db.add(job)
    db.commit()
    db.refresh(job)
    return {"status": "queued", "job_id": job.id, "channel_id": job.channel_id, "start_msg_id": job.start_msg_id}


@app.get("/api/index-jobs/pending", dependencies=[Depends(verify_api_key)])
def get_pending_index_jobs(db: Session = Depends(get_db)):
    rows = db.query(IndexJob).filter(IndexJob.status == "pending").order_by(IndexJob.id.asc()).limit(5).all()
    return [
        {"id": r.id, "channel_id": r.channel_id, "start_msg_id": r.start_msg_id, "end_msg_id": r.end_msg_id}
        for r in rows
    ]


@app.post("/api/index-jobs/{job_id}/finish", dependencies=[Depends(verify_api_key)])
def finish_index_job(job_id: int, indexed: int = 0, skipped: int = 0, status: str = "done", db: Session = Depends(get_db)):
    from datetime import datetime
    job = db.query(IndexJob).filter(IndexJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    job.status = status
    job.indexed_count = indexed
    job.skipped_count = skipped
    job.finished_at = datetime.utcnow()
    db.commit()
    return {"status": job.status, "job_id": job.id, "indexed": indexed, "skipped": skipped}



@app.get("/api/archive/status", dependencies=[Depends(verify_api_key)])
def archive_status():
    if not mongo_sync.configured():
        return {"enabled": False}
    try:
        return {"enabled": True, "counts": mongo_sync.archive_status()}
    except Exception:
        raise HTTPException(503, "MongoDB unavailable") from None


async def serve_media(request, item, download=False):
    try:
        archived = await asyncio.to_thread(mongo_sync.archived_response, request, item, download)
        if archived is not None:
            archived.headers["X-Media-Source"] = "GridFS"
            return archived
    except HTTPException:
        raise
    except Exception as exc:
        logging.warning("GridFS unavailable (%s)", type(exc).__name__)
    return await stream_post(request, item, download=download)


@app.api_route("/api/stream/{item_id}", methods=["GET", "HEAD"])
async def web_stream(request: Request, item_id: int, db: Session = Depends(get_db)):
    item = db.get(MediaItem, item_id)
    if not item or item.source == "seed_demo":
        raise HTTPException(404, "Unknown lecture")
    db.expunge(item)
    db.close()
    return await serve_media(request, item)


@app.get("/api/download/{item_id}")
async def download_media_item(request: Request, item_id: int, kind: str = Query("video"), db: Session = Depends(get_db)):
    """Proxy download endpoint forcing Content-Disposition: attachment for cross-origin Video & PDF files."""
    item = db.query(MediaItem).filter(MediaItem.id == item_id).first()
    if not item or item.source == "seed_demo":
        raise HTTPException(status_code=404, detail="Media item not found")

    if kind.lower() == "pdf":
        src_url = (item.notes_pdf_url or item.file_url or "").strip()
        default_ext = ".pdf"
        default_ct = "application/pdf"
    else:
        src_url = (item.file_url or "").strip()
        default_ext = ".mp4" if item.media_type == "video" else (".pdf" if item.media_type == "pdf" else ".jpg")
        default_ct = "video/mp4" if item.media_type == "video" else "application/octet-stream"

    if not src_url:
        raise HTTPException(status_code=404, detail="Download URL not available for this item")

    if telegram_link(src_url):
        if src_url != item.file_url or (kind.lower()=="pdf" and item.media_type=="video"):
            raise HTTPException(404, "No separate notes attached")
        db.expunge(item)
        db.close()
        return await serve_media(request, item, download=True)

    safe_title = re.sub(r"[^A-Za-z0-9._-]+", "_", (item.title or f"BETA_item_{item.id}")).strip("_")[:80]
    ext = default_ext
    url_path = src_url.split("?")[0].lower()
    for candidate in (".mp4", ".mkv", ".webm", ".mov", ".pdf", ".jpg", ".jpeg", ".png", ".zip"):
        if url_path.endswith(candidate):
            ext = candidate
            break
    filename = safe_title if safe_title.lower().endswith(ext) else f"{safe_title}{ext}"

    # Support local static file path if stored locally
    local_candidate = (ROOT_DIR / src_url.lstrip("/")) if src_url.startswith("/") else None
    if local_candidate and not local_candidate.resolve().is_relative_to((APP_DIR / "assets").resolve()):
        raise HTTPException(404, "Unknown asset")
    if local_candidate and local_candidate.is_file():
        return FileResponse(
            str(local_candidate),
            media_type=default_ct,
            filename=filename,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    client = httpx.AsyncClient(timeout=httpx.Timeout(connect=15.0, read=120.0, write=30.0, pool=15.0), follow_redirects=True)
    try:
        req = client.build_request("GET", src_url, headers={"User-Agent": "Mozilla/5.0 (BETA MBBS Study App)"})
        resp = await client.send(req, stream=True)
        if resp.status_code >= 400:
            await resp.aclose()
            await client.aclose()
            return RedirectResponse(url=src_url, status_code=302)
    except Exception:
        await client.aclose()
        return RedirectResponse(url=src_url, status_code=302)

    content_type = resp.headers.get("content-type", default_ct)
    content_length = resp.headers.get("content-length")
    headers = {
        "Content-Disposition": f'attachment; filename="{filename}"',
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "no-cache",
    }
    if content_length:
        headers["Content-Length"] = content_length

    async def file_stream():
        try:
            async for chunk in resp.aiter_bytes(chunk_size=1024 * 128):
                yield chunk
        finally:
            await resp.aclose()
            await client.aclose()

    return StreamingResponse(file_stream(), media_type=content_type, headers=headers)

# ── Serve BETA App ────────────────────────────────────────────────────────────

@app.get("/manifest.json")
def manifest():
    p = APP_DIR / "manifest.json"
    return FileResponse(str(p)) if p.exists() else JSONResponse({"name": "BETA"})

@app.get("/sw.js")
def sw():
    p = APP_DIR / "sw.js"
    return FileResponse(str(p), media_type="application/javascript") if p.exists() else JSONResponse({}, status_code=404)

@app.get("/{full_path:path}")
def serve_spa(full_path: str):
    if full_path == "api":
        return RedirectResponse("/docs")
    if full_path.startswith(("api/", "static/")):
        raise HTTPException(status_code=404, detail="API endpoint not found")
    index_file = APP_DIR / "index.html"
    return FileResponse(str(index_file)) if index_file.exists() else JSONResponse({"message": "BETA API running"})
