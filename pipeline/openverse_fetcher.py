"""CLI wrapper for fetching CC-licensed medical diagrams & PBR reference textures from Openverse."""
import asyncio
import json
import sys
from api.openverse_client import search_openverse


async def main():
    query = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else "human heart anatomy diagram"
    data = await search_openverse(query, page_size=10)
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
