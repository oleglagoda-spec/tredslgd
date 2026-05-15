from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Optional

from playwright.async_api import Page, TimeoutError as PlaywrightTimeoutError


class OAuthFlowError(Exception):
    pass


class PopupBlockedError(OAuthFlowError):
    pass


class PopupClosedByUserError(OAuthFlowError):
    pass


class StorageStateSaveError(OAuthFlowError):
    pass


async def oauth_popup_login_and_save_state(
    page: Page,
    continue_button_selector: str,
    storage_state_path: Path,
    login_success_selector: Optional[str] = None,
    popup_timeout_ms: int = 15000,
    manual_interaction_timeout_s: int = 300,
    post_close_settle_timeout_ms: int = 15000,
) -> Path:
    context = page.context
    storage_state_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        async with page.expect_popup(timeout=popup_timeout_ms) as popup_info:
            await page.locator(continue_button_selector).click()
        popup = await popup_info.value
    except PlaywrightTimeoutError as exc:
        raise PopupBlockedError(
            "OAuth popup did not open in time (blocked popup or invalid selector)."
        ) from exc

    await popup.wait_for_load_state("domcontentloaded", timeout=popup_timeout_ms)
    await popup.bring_to_front()

    try:
        await popup.wait_for_event("close", timeout=manual_interaction_timeout_s * 1000)
    except PlaywrightTimeoutError as exc:
        raise PopupClosedByUserError(
            f"Manual OAuth not completed within {manual_interaction_timeout_s} seconds."
        ) from exc

    await page.bring_to_front()
    try:
        await page.wait_for_load_state("networkidle", timeout=post_close_settle_timeout_ms)
    except PlaywrightTimeoutError:
        # Some apps keep long-lived requests; continue anyway.
        pass

    if login_success_selector:
        try:
            await page.locator(login_success_selector).wait_for(
                state="visible",
                timeout=post_close_settle_timeout_ms,
            )
        except PlaywrightTimeoutError as exc:
            raise PopupClosedByUserError(
                "Popup closed, but login success marker not found on main page."
            ) from exc

    last_error: Exception | None = None
    for attempt in range(1, 6):
        try:
            await context.storage_state(path=str(storage_state_path))
            json.loads(storage_state_path.read_text(encoding="utf-8"))
            return storage_state_path
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            await asyncio.sleep(0.5 * attempt)

    raise StorageStateSaveError(
        f"Failed to save storage_state after retries: {last_error}"
    )
