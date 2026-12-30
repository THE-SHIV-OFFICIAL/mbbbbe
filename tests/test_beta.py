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
                item = dict(title=f"Lec {n}",description="Haematology",year=1,subject="Sample",chapter="Unit 1",media_type="video",
                            tg_channel_id=job["channel_id"],tg_message_id=20-n,file_url="https://example.org/sample.mp4")
                assert c.post("/api/index",json=item).json()["status"] == "indexed_and_notified"
                assert c.post("/api/index",json=item).json()["status"] == "duplicate_skipped"
            assert c.get("/api/media?subject=Sample&limit=1&offset=1").json()[0]["title"] == "Lec 2"
            assert len(c.get("/api/media?q=Hametology&subject=Sample").json()) == 3
            url = "/api/media?year=1&subject=Sample&limit=2&after_id="
            first = c.get(url+"0").json()
            second = c.get(url+str(first[-1]["id"])).json()
            assert len(first)==2 and len(second)==1 and first[-1]["id"] < second[0]["id"]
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


def test_live_progress():
    from bot.progress import Progress
    import json
    async def run():
        messages = []
        def telegram(req):
            messages.append((req.url.path.split("/")[-1], json.loads(req.content)))
            return httpx.Response(200, json={"ok": True, "result": {"message_id": 101}})
        progress = Progress(dict(id=7, channel_id="-100001", start_msg_id=1), "mock", [22, 22, ""])
        async with httpx.AsyncClient(transport=httpx.MockTransport(telegram)) as client:
            await progress.publish(client)
            for i, media in enumerate(["video", "pdf", "photo"]):
                progress.record(10-i, {"status":"indexed_and_notified", "media_type":media})
            progress.start -= 30
            await progress.publish(client)
            report = messages[-1][1]["text"]
            assert all(word in report for word in ("30%", "Videos 1", "PDFs 1", "Photos 1", "IST", "Finish", "Remaining"))
            progress.record(7, {"status":"duplicate_skipped"})
            progress.record(6, None)
            progress.status = "Completed"
            await progress.publish(client)
            assert [m[0] for m in messages] == ["sendMessage","editMessageText","editMessageText"]
            assert messages[-1][1]["message_id"] == 101
            assert "100%" in progress.text() and "Duplicates 1 · Skipped 1" in progress.text()
    asyncio.run(run())
