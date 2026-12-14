"""Text hosting helpers.

The original bot posted to ``spaceb.in`` and ``batbin.me``.  Both services
changed or disappeared, so Zara now uses ``pastes.dev`` (the current public
Pastebin-compatible API) with ``envs.sh`` as a secondary host.
"""

from __future__ import annotations

import httpx


async def _pastes_dev(text: str) -> dict | None:
    try:
        async with httpx.AsyncClient(timeout=40) as client:
            response = await client.post(
                "https://api.pastes.dev/post",
                content=text.encode("utf-8"),
                headers={"Content-Type": "text/plain; charset=utf-8"},
            )
        if response.status_code in (200, 201):
            key = (response.json() or {}).get("key")
            if key:
                return {
                    "link": f"https://pastes.dev/{key}",
                    "raw": f"https://api.pastes.dev/{key}",
                    "host": "pastes.dev",
                }
    except Exception:  # noqa: BLE001
        pass
    return None


async def _envs_sh(text: str) -> dict | None:
    try:
        async with httpx.AsyncClient(timeout=40) as client:
            response = await client.post("https://envs.sh", content=text.encode("utf-8"))
        if response.status_code == 200:
            url = response.text.strip()
            if url.startswith("http"):
                return {"link": url, "raw": url, "host": "envs.sh"}
    except Exception:  # noqa: BLE001
        pass
    return None


async def upload_text(text: str) -> dict | None:
    if not text.strip():
        return None
    return await _pastes_dev(text) or await _envs_sh(text)


# Backwards-compatible aliases for older plugins.
async def spacebin(text: str):
    result = await upload_text(text)
    if not result:
        return False
    return {"result": result}


async def batbin(text: str):
    result = await upload_text(text)
    return result["link"] if result else False
