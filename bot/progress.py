"""One editable Telegram status per recipient for a manual history scan."""
import asyncio
from collections import Counter
from datetime import datetime, timedelta, timezone
import time

import httpx

IST = timezone(timedelta(hours=5, minutes=30))


def duration(seconds):
    h, rem = divmod(int(seconds), 3600)
    m, s = divmod(rem, 60)
    return f"{h:02}:{m:02}:{s:02}"


class Progress:
    def __init__(self, job, token, recipients):
        self.job = job
        self.token = token
        self.targets = {str(chat): None for chat in recipients if chat and str(chat) != "0"}
        self.retry_at = {}
        self.start = time.monotonic()
        self.started = datetime.now(IST)
        self.first = max(1, int(job.get("start_msg_id") or 0))
        self.top = self.last = None
        self.scanned = self.skipped = self.duplicates = 0
        self.counts = dict(video=0, pdf=0, photo=0)
        self.catalog = self.copied = 0
        self.status = "Scanning"
        self.reasons = Counter()
        self.detected = Counter()

    def record(self, message_id, result):
        if self.top is None:
            self.top = message_id
        self.last = message_id
        self.scanned += 1
        if result and result.get("copied"):
            self.copied += 1
        if result and result.get("mongo"):
            self.catalog += 1
        if result and result.get("media_type"):
            self.detected[result["media_type"]] += 1
        if not result:
            self.skipped += 1
            self.reasons["No attachment"] += 1
        elif result["status"] == "indexed_and_notified":
            self.counts[result["media_type"]] += 1
        elif result["status"] == "duplicate_skipped":
            self.duplicates += 1
        else:
            self.skipped += 1
            label = {
                "skipped_protected": "Protected",
                "skipped_relay": "Already relayed from source",
                "skipped_destination": "Same destination",
                "skipped_unapproved": "Source not approved",
                "skipped_unsupported": "Unsupported format",
            }.get(result["status"], "Other")
            self.reasons[label] += 1

    def complete(self):
        if any(self.counts.values()):
            self.status = "Completed"
        elif self.duplicates:
            self.status = "Already indexed"
        else:
            self.status = "No files indexed"

    def text(self):
        elapsed = time.monotonic() - self.start
        now = datetime.now(IST)
        done = self.status in ("Completed", "Already indexed", "No files indexed")
        fraction = 0
        if self.top is not None:
            fraction = (self.top - self.last + 1) / (self.top - self.first + 1)
        pct = 100 if done else min(99, int(fraction * 100))
        eta = "Calculating…"
        if done:
            eta = "00:00:00"
        elif self.status != "Scanning":
            eta = "Unavailable"
        elif self.scanned >= 3 and 0 < fraction < 1:
            left = elapsed * (1 - fraction) / fraction
            finish = now + timedelta(seconds=left)
            eta = f"~{duration(left)} · Finish {finish:%d %b %I:%M %p} IST"
        bar = "▰" * (pct // 10) + "▱" * (10 - pct // 10)
        c = self.counts
        details = " · ".join(f"{label} {n}" for label, n in self.reasons.items())
        if self.reasons["Protected"]:
            details += "\nProtected files cannot be copied. Use originals you can share."
        if self.reasons["Same destination"]:
            details += "\nChoose a separate archive channel."
        if self.reasons["Source not approved"]:
            details += "\nCheck the source ID in STREAM_CHANNEL_IDS."
        found = self.detected
        return (
            f"📚 BETA INDEX #{self.job['id']} · {self.status}\n"
            f"Channel {self.job['channel_id']}\n"
            f"{bar} {pct}% · ID range estimate\n"
            f"Scanned {self.scanned} posts · New files {sum(c.values())}\n\n"
            f"Detected {found['video']} videos · {found['pdf']} PDFs · {found['photo']} photos\n"
            f"New 🎬 Videos {c['video']}   📄 PDFs {c['pdf']}   🖼 Photos {c['photo']}\n"
            f"New channel copies {self.copied}\n"
            f"Duplicates {self.duplicates} · Skipped {self.skipped}\n\n"
            + (details + "\n\n" if details else "")
            + (f"MongoDB entries {self.catalog} · /archive for file copies\n" if self.catalog else "")
            + f"Started {self.started:%I:%M:%S %p} IST\n"
            f"Updated {now:%d %b %I:%M:%S %p} IST\n"
            f"Elapsed {duration(elapsed)}\nRemaining {eta}"
        )

    async def publish(self, client, selected=None):
        if not self.token:
            return
        for chat, mid in self.targets.items():
            if selected is not None and chat not in selected:
                continue
            if self.retry_at.get(chat, 0) > time.monotonic():
                continue
            self.retry_at.pop(chat, None)
            method = "editMessageText" if mid else "sendMessage"
            body = {"chat_id": chat, "text": self.text()}
            if mid:
                body["message_id"] = mid
            try:
                response = await client.post(f"https://api.telegram.org/bot{self.token}/{method}", json=body)
                data = response.json()
                if data.get("ok"):
                    self.targets[chat] = data["result"]["message_id"]
                elif response.status_code == 429:
                    self.retry_at[chat] = time.monotonic() + int(data.get("parameters", {}).get("retry_after", 30))
                elif mid and "not found" in data.get("description", "").lower():
                    self.targets[chat] = None
                    self.retry_at[chat] = time.monotonic()+1
                else:
                    print(f"[INDEX STATUS] Telegram HTTP {response.status_code}", flush=True)
            except (httpx.HTTPError, ValueError, KeyError, TypeError):
                print("[INDEX STATUS] Could not update Telegram", flush=True)

    async def finish(self, client):
        await self.publish(client)
        if self.retry_at:
            wait = max(self.retry_at.values()) - time.monotonic()
            if wait <= 60:
                await asyncio.sleep(max(0, wait) + 0.1)
                await self.publish(client, set(self.retry_at))
            else:
                print("[INDEX STATUS] Telegram cooldown exceeds 60 seconds", flush=True)

    async def live(self, client):
        while True:
            await asyncio.sleep(12)
            await self.publish(client)
