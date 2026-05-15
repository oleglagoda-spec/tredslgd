from __future__ import annotations

from pathlib import Path

from playwright.async_api import BrowserContext


def session_file(base_dir: Path, account_id: str) -> Path:
    return base_dir / f"{account_id}.json"


async def save_storage_state(context: BrowserContext, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    await context.storage_state(path=str(path))
