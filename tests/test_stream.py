from types import SimpleNamespace
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from api import main
from api.stream import CHUNK


class FakeSource:
    def __init__(self, data):
        self.data = data
        self.chat = SimpleNamespace(id=-100123456789, username="sample", has_protected_content=False)
        self.protected = False

    async def get_messages(self, channel, post):
        assert channel == self.chat.id and post == 3
        return SimpleNamespace(chat=self.chat, photo=None, document=None, empty=False, has_protected_content=self.protected,
                               video=SimpleNamespace(mime_type="video/webm", file_size=len(self.data)))

    async def stream_media(self, media, offset, limit):
        for i in range(offset, offset + limit):
            yield self.data[i*CHUNK:(i+1)*CHUNK]


def insert_lecture(db):
    db.add(main.MediaItem(title="Playback test", subject="Anatomy", year=1, chapter="Thorax",
                          media_type="video", file_url="https://t.me/sample/3",
                          tg_channel_id="-100123456789", tg_message_id=3))
    db.commit()


def test_stream(monkeypatch):
    engine=create_engine("sqlite://",poolclass=StaticPool,connect_args={"check_same_thread":False})
    factory=sessionmaker(bind=engine)
    monkeypatch.setattr(main,"engine",engine)
    monkeypatch.setattr(main,"SessionLocal",factory)
    monkeypatch.delenv("STREAM_CHANNEL_IDS",raising=False)
    monkeypatch.setenv("PUBLIC_APP_URL","https://study.example")
    def sessions():
        with factory() as db:
            yield db
    main.app.dependency_overrides[main.get_db]=sessions
    data=bytes(range(251))*9000
    source=FakeSource(data)
    monkeypatch.setattr(main.app.state,"telegram",source,raising=False)
    try:
        with TestClient(main.app) as c:
            with factory() as db:
                insert_lecture(db)
            item=c.get("/api/media?q=Playback").json()[0]
            path=f"/api/stream/{item['id']}"
            assert item["file_url"]=="https://study.example"+path
            assert c.head(path).headers["content-length"]==str(len(data))
            for value,start,end in [("0-1",0,2),("1048570-1048585",1048570,1048586),
                                    ("1050000-",1050000,len(data)),("-16",len(data)-16,len(data))]:
                r=c.get(path, headers={"Range":"bytes="+value})
                assert r.status_code==206 and r.content==data[start:end]
                assert r.headers["content-range"]==f"bytes {start}-{end-1}/{len(data)}"
            for value in ["-0","2-1","9999999-","1-2,8-9"]:
                assert c.get(path,headers={"Range":"bytes="+value}).status_code==416
            r=c.get(f"/api/download/{item['id']}")
            assert r.content==data and r.headers["content-disposition"].startswith("attachment")
            source.chat.username=None
            assert c.get(path).status_code==403
            monkeypatch.setenv("STREAM_CHANNEL_IDS", str(source.chat.id))
            assert c.get(path).status_code==200
            source.protected=True
            assert c.get(path).status_code==403
            main.app.state.telegram=None
            assert c.get(path).status_code==503
    finally:
        main.app.dependency_overrides.clear()
        engine.dispose()
