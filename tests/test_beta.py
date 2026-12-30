import asyncio
from unittest.mock import AsyncMock, patch
import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import sessionmaker
from api import main
from bot.parser import parse_metadata
from bot.transport import request


def test_api(monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(main, "SessionLocal", factory)
    monkeypatch.setattr(main, "API_SECRET_KEY", "test")
    def session():
        with factory() as db:
            yield db
    main.app.dependency_overrides[main.get_db] = session
    try:
        with TestClient(main.app) as c:
            assert c.get("/api/health").json()["status"] == "ok"
            assert c.get("/static/assets/lab.js").headers["content-type"].startswith(("application/javascript","text/javascript"))
            assert c.get("/static/assets/missing.glb").status_code == 404
            assert c.get("/api/unknown").status_code == 404
            job = {"channel_id":"-1001234567890"}
            url = "/api/index-jobs"
            assert c.post(url,json=job).status_code == 401
            c.headers.update({"X-API-Key":"test"})
            assert c.post(url,json=dict(job,start_msg_id=7,end_msg_id=1)).status_code == 422
            ident = c.post(url,json=job).json()["job_id"]
            assert c.post(url,json=job).json()["job_id"] == ident
            assert len(c.get(url+"/pending").json()) == 1
            assert c.post(f"{url}/{ident}/finish").status_code == 200
            assert c.get(url+"/pending").json() == []
            for n in [12,2,1]:
                item = dict(title=f"Lec {n}",year=1,subject="Sample",chapter="Unit 1",media_type="video",
                            tg_channel_id=job["channel_id"],tg_message_id=20-n,file_url="https://example.org/sample.mp4")
                assert c.post("/api/index",json=item).json()["status"] == "indexed_and_notified"
                assert c.post("/api/index",json=item).json()["status"] == "duplicate_skipped"
            assert c.get("/api/media?subject=Sample&limit=1&offset=1").json()[0]["title"] == "Lec 2"
            assert c.get("/api/quiz/questions?year=1&difficulty=all").json()
            assert c.get("/download/android.apk",headers={"Range":"bytes=0-3"}).content == bytes.fromhex("504b0304")
    finally:
        main.app.dependency_overrides.clear()
        engine.dispose()


def test_retry():
    async def run():
        replies = iter([httpx.Response(429, headers={"Retry-After":"7"}),httpx.Response(200)])
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda req:next(replies))) as c:
            with patch("bot.transport.asyncio.sleep",new_callable=AsyncMock) as wait:
                assert (await request(c,"POST","https://example.org")).status_code == 200
                wait.assert_awaited_once_with(7)
    asyncio.run(run())


def test_parser():
    assert parse_metadata("Year 2 Pharmacology\nChapter: ANS","part_3.pdf")[:3] == (2,"Pharmacology","ANS")
