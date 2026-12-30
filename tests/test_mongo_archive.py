"""Run against an isolated local mongod with BETA_TEST_MONGO=1 (loopback only)."""
import asyncio
import os
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from api import main, mongo_sync as store


class Telegram:
    def __init__(self, files):
        self.files = files

    async def get_messages(self, channel, post):
        kind, mime, data = self.files[post]
        media = SimpleNamespace(mime_type=mime, file_size=len(data), data=data)
        return SimpleNamespace(chat=SimpleNamespace(id=channel, username=None, has_protected_content=False),
                               has_protected_content=False, empty=False,
                               video=media if kind=="video" else None,
                               document=media if kind=="pdf" else None,
                               photo=media if kind=="photo" else None)

    async def stream_media(self, media, offset, limit):
        for i in range(offset, offset+limit):
            yield media.data[i*store.CHUNK:(i+1)*store.CHUNK]


@pytest.mark.skipif(os.getenv("BETA_TEST_MONGO")!="1", reason="Requires local MongoDB on port 27037")
def test_archive(monkeypatch):
    monkeypatch.setenv("MONGO_URI", "mongodb://127.0.0.1:27037")
    monkeypatch.setenv("MONGO_DB_NAME", "MBBS_test_"+uuid4().hex)
    monkeypatch.setenv("STREAM_CHANNEL_IDS", "-100123456789")
    monkeypatch.setenv("OWNER_ID", "123456")
    monkeypatch.delenv("BETA_EMBED_INDEXER", raising=False)
    store._connect.cache_clear()
    db = store.database()
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread":False})
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(main, "SessionLocal", factory)
    monkeypatch.setattr(main,"API_SECRET_KEY","test")
    def session():
        with factory() as sql:
            yield sql
    main.app.dependency_overrides[main.get_db] = session
    sample = os.getenv("BETA_TEST_MP4")
    video = Path(sample).read_bytes() if sample else bytes(range(251))*75000
    files = {1:("video","video/mp4",video),2:("pdf","application/pdf",b"%PDF-1.4\n%%EOF"),
             3:("photo","image/jpeg",b"\xff\xd8\xff\xd9")}
    client = Telegram(files)
    try:
        with TestClient(main.app) as api:
            assert api.get("/api/archive/status").status_code==401
            api.headers.update({"X-API-Key":"test"})
            for n,(kind,mime,data) in files.items():
                source = "bot_upload" if n==3 else "telegram_userbot"
                payload = dict(title=f"GridFS sample {n}", subject="Sample", chapter="Test",year=2,
                               media_type=kind, tg_channel_id="123456" if n==3 else "-100123456789",
                               tg_message_id=n,source=source,file_url=f"https://t.me/c/123456789/{n}")
                r = api.post("/api/index",json=payload).json()
                assert r["mongo"]=="catalog_saved"
                assert api.post("/api/index",json=payload).json()["status"]=="duplicate_skipped"
                doc = store.claim(source)
                assert not store.claim(source)
                asyncio.run(store.copy_one(client, doc))
                api.post("/api/index",json=payload)
                assert not store.claim(source)
            assert api.get("/api/archive/status").json()["counts"]=={"ready":3}
            assert db.media.files.count_documents({})==3
            with factory() as sql:
                sql.query(main.MediaItem).filter_by(subject="Sample").delete()
                sql.commit()
            store.restore_catalog(factory, main.IndexPayload, main.MediaItem)
            rows=api.get("/api/media?q=GridFS").json()
            assert len(rows)==3
            for row in rows:
                n=int(row["title"][-1])
                kind,mime,data=files[n]
                url=f"/api/stream/{row['id']}"
                assert url in row["file_url"]
                assert int(api.head(url).headers["content-length"])==len(data)
                response=api.get(url)
                assert response.headers["content-type"]==mime and response.content==data
                assert api.get(f"/api/download/{row['id']}?kind={kind}").content==data
                assert api.get(url,headers={"Range":"bytes=-3"}).content==data[-3:]
                assert api.get(url,headers={"Range":f"bytes={len(data)}-"}).status_code==416
                if n==1:
                    r=api.get(url,headers={"Range":"bytes=1048574-1048610"})
                    assert r.status_code==206 and r.content==data[1048574:1048611]
                    if sample:
                        Path(sample+".served.mp4").write_bytes(response.content)
                    monkeypatch.delenv("STREAM_CHANNEL_IDS")
                    assert api.get(url).status_code==403
                    monkeypatch.setenv("STREAM_CHANNEL_IDS","-100123456789")
    finally:
        main.app.dependency_overrides.pop(main.get_db)
        db.client.drop_database(db.name)
        db.client.close()
        store._connect.cache_clear()
