"""Bounded retries for idempotent requests between the bot and BETA."""
import asyncio
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import httpx


def retry_delay(response, attempt):
    raw = response.headers.get("Retry-After", "")
    if raw.isdecimal():
        return int(raw)
    try:
        return max(0, (parsedate_to_datetime(raw) - datetime.now(timezone.utc)).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return 2 ** attempt


async def request(client, method, url, **kwargs):
    for attempt in range(4):
        try:
            response = await client.request(method, url, **kwargs)
        except httpx.TransportError:
            if attempt == 3:
                raise
            await asyncio.sleep(2 ** attempt)
            continue
        if response.status_code not in (429, 502, 503, 504) or attempt == 3:
            return response
        delay = retry_delay(response, attempt)
        if delay > 60:
            return response
        await asyncio.sleep(delay)
