import os
import httpx

OPENVERSE_API = "https://api.openverse.org/v1/images/"


async def search_openverse(query: str, page_size: int = 8) -> dict:
    """Fetch CC-licensed medical diagrams/textures via Openverse API."""
    headers = {"User-Agent": os.getenv("OPENVERSE_USER_AGENT", "BETA-MBBS-StudyApp/1.0")}
    params = {
        "q": query,
        "page_size": max(1, min(page_size, 20)),
        "mature": "false",
    }
    try:
        async with httpx.AsyncClient(timeout=12.0, headers=headers) as client:
            res = await client.get(OPENVERSE_API, params=params)
            res.raise_for_status()
            data = res.json()
            results = []
            for item in data.get("results", []):
                results.append({
                    "id": item.get("id"),
                    "title": item.get("title", "Medical Diagram"),
                    "url": item.get("url"),
                    "thumbnail": item.get("thumbnail") or item.get("url"),
                    "creator": item.get("creator", "Openverse Contributor"),
                    "license": item.get("license", "cc"),
                    "source": item.get("source", "openverse"),
                    "foreign_landing_url": item.get("foreign_landing_url"),
                })
            return {"query": query, "count": len(results), "results": results}
    except Exception as exc:
        return {"query": query, "count": 0, "results": [], "error": str(exc)}
