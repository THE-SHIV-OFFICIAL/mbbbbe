from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Text, DateTime, Boolean, Float, UniqueConstraint
)
from api.database import Base


class MediaItem(Base):
    """Auto-indexed lecture video, PDF note, or diagram photo from Telegram channel or /upload."""
    __tablename__ = "media_items"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False, index=True)
    description = Column(Text, default="")
    media_type = Column(String(32), nullable=False, index=True)  # video | pdf | photo
    year = Column(Integer, nullable=False, index=True)
    subject = Column(String(100), nullable=False, index=True)
    chapter = Column(String(160), nullable=False, index=True)
    topic = Column(String(160), default="", index=True)
    teacher_name = Column(String(120), default="BETA Faculty", index=True)
    content_hash = Column(String(64), default="", index=True)
    file_url = Column(Text, nullable=False)
    notes_pdf_url = Column(Text, default="")
    subtitle_vtt_url = Column(Text, default="")
    thumbnail_url = Column(Text, default="")
    quality_options = Column(String(120), default="360p,480p,720p,1080p")
    duration_sec = Column(Integer, default=0)
    file_size_mb = Column(String(32), default="")
    tg_channel_id = Column(String(64), default="", index=True)
    tg_message_id = Column(Integer, nullable=True, index=True)
    tg_file_id = Column(String(255), default="")
    source = Column(String(32), default="telegram_userbot")
    views = Column(Integer, default=0)
    downloads = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint("tg_channel_id", "tg_message_id", name="uq_channel_msg"),
    )


class PracticalItem(Base):
    __tablename__ = "practical_items"

    id = Column(Integer, primary_key=True, index=True)
    year = Column(Integer, nullable=False, index=True)
    subject = Column(String(100), nullable=False, index=True)
    paper_name = Column(String(120), nullable=False)
    title = Column(String(255), nullable=False)
    model_3d_key = Column(String(64), nullable=False)
    summary = Column(Text, default="")
    viva_notes = Column(Text, default="")
    reagents_or_tools = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)


class UserProfile(Base):
    __tablename__ = "user_profiles"

    id = Column(Integer, primary_key=True, index=True)
    device_id = Column(String(120), unique=True, index=True, nullable=False)
    full_name = Column(String(120), nullable=False, default="Future Doctor")
    course = Column(String(40), nullable=False, default="MBBS")
    year = Column(String(32), nullable=False, default="1st Year")
    theme_mode = Column(String(16), default="dark")
    downloads_count = Column(Integer, default=0)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class IndexedChannel(Base):
    __tablename__ = "indexed_channels"

    id = Column(Integer, primary_key=True, index=True)
    channel_id = Column(String(64), unique=True, nullable=False)
    title = Column(String(200), default="")
    default_year = Column(Integer, default=1)
    default_subject = Column(String(100), default="Anatomy")
    active = Column(Boolean, default=True)
    last_message_id = Column(Integer, default=0)
    added_at = Column(DateTime, default=datetime.utcnow)


class QuizQuestion(Base):
    """Year-, Subject-, Chapter-wise MCQ bank with Easy/Medium/Hard & detailed solutions."""
    __tablename__ = "quiz_questions"

    id = Column(Integer, primary_key=True, index=True)
    year = Column(Integer, nullable=False, index=True)
    subject = Column(String(100), nullable=False, index=True)
    chapter = Column(String(160), nullable=False, index=True)
    topic = Column(String(160), default="", index=True)
    teacher_name = Column(String(120), default="BETA Faculty", index=True)
    content_hash = Column(String(64), default="", index=True)
    difficulty = Column(String(16), nullable=False, index=True)  # easy | medium | hard
    question = Column(Text, nullable=False)
    option_a = Column(Text, nullable=False)
    option_b = Column(Text, nullable=False)
    option_c = Column(Text, nullable=False)
    option_d = Column(Text, nullable=False)
    correct_index = Column(Integer, nullable=False)  # 0=A, 1=B, 2=C, 3=D
    explanation = Column(Text, nullable=False)


class QuizAttempt(Base):
    """Tracks student quiz marks & improvement across attempts."""
    __tablename__ = "quiz_attempts"

    id = Column(Integer, primary_key=True, index=True)
    device_id = Column(String(120), nullable=False, index=True)
    year = Column(Integer, nullable=False)
    subject = Column(String(100), nullable=False)
    chapter = Column(String(160), nullable=False)  # "FULL SUBJECT" or chapter name
    difficulty = Column(String(16), nullable=False)
    score = Column(Integer, nullable=False)
    total = Column(Integer, nullable=False)
    percentage = Column(Float, nullable=False)
    improvement_pct = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow)


class AppNotification(Base):
    """Broadcast messages & new /upload alerts delivered inside the BETA app."""
    __tablename__ = "app_notifications"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    notif_type = Column(String(32), default="broadcast")  # broadcast | upload
    action_url = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)


class ActivityLog(Base):
    """Stores every student action (view, download, quiz, profile) with client IP."""
    __tablename__ = "activity_logs"

    id = Column(Integer, primary_key=True, index=True)
    device_id = Column(String(120), default="", index=True)
    user_name = Column(String(120), default="Student")
    action = Column(String(64), nullable=False, index=True)
    detail = Column(Text, default="")
    client_ip = Column(String(64), default="unknown", index=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class IndexJob(Base):
    """Manual full-channel indexing queue triggered by /manualindex in Telegram Bot."""
    __tablename__ = "index_jobs"

    id = Column(Integer, primary_key=True, index=True)
    channel_id = Column(String(64), nullable=False, index=True)
    start_msg_id = Column(Integer, default=0)
    end_msg_id = Column(Integer, default=0)  # 0 = up to latest message
    status = Column(String(24), default="pending", index=True)  # pending | running | done | failed
    indexed_count = Column(Integer, default=0)
    skipped_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    finished_at = Column(DateTime, nullable=True)
