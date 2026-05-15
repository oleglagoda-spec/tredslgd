from __future__ import annotations

from pathlib import Path
from typing import Optional

from playwright.async_api import Browser, BrowserContext, Page, Error as PlaywrightError, async_playwright

from control_center.models import AccountConfig, AppConfig, ProxyConfig
from control_center.services.oauth_flow import (
    PopupBlockedError,
    PopupClosedByUserError,
    StorageStateSaveError,
    oauth_popup_login_and_save_state,
)
from control_center.storage.session_store import save_storage_state, session_file


class BrowserGateway:
    def __init__(self, app_config: AppConfig, sessions_dir: Path) -> None:
        self._app_config = app_config
        self._sessions_dir = sessions_dir
        self._pw = None

    async def __aenter__(self) -> "BrowserGateway":
        self._pw = await async_playwright().start()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if self._pw:
            await self._pw.stop()

    async def run_account_once(
        self,
        account: AccountConfig,
        proxy: Optional[ProxyConfig],
    ) -> str:
        state_path = session_file(self._sessions_dir, account.account_id)
        first_login = not state_path.exists()
        browser, context, page = await self._open_context(account, proxy)
        try:
            await page.goto(self._app_config.threads_url, wait_until="domcontentloaded")

            if first_login and not self._app_config.headless:
                await page.bring_to_front()
                try:
                    await oauth_popup_login_and_save_state(
                        page=page,
                        continue_button_selector=self._app_config.oauth_continue_selector,
                        storage_state_path=state_path,
                        login_success_selector=(
                            self._app_config.oauth_login_success_selector or None
                        ),
                        popup_timeout_ms=self._app_config.oauth_popup_timeout_ms,
                        manual_interaction_timeout_s=self._app_config.interactive_login_seconds,
                        post_close_settle_timeout_ms=self._app_config.oauth_settle_timeout_ms,
                    )
                    return f"{account.account_id}: OAuth popup flow completed, session saved"
                except PopupBlockedError:
                    await page.wait_for_timeout(self._app_config.interactive_login_seconds * 1000)
                    await save_storage_state(context, state_path)
                    return (
                        f"{account.account_id}: popup not detected, used manual fallback, "
                        "session saved"
                    )
                except (PopupClosedByUserError, StorageStateSaveError) as exc:
                    # Keep best effort state in case partial auth completed before close.
                    await save_storage_state(context, state_path)
                    raise RuntimeError(
                        f"{account.account_id}: OAuth flow interrupted: {exc}"
                    ) from exc

            await page.wait_for_timeout(2000)
            await save_storage_state(context, state_path)
            return f"{account.account_id}: context ok, session saved"
        finally:
            await context.close()
            await browser.close()

    async def _open_context(
        self,
        account: AccountConfig,
        proxy: Optional[ProxyConfig],
    ) -> tuple[Browser, BrowserContext, Page]:
        launch_proxy = None
        if proxy:
            launch_proxy = {
                "server": proxy.server,
                "username": proxy.username or None,
                "password": proxy.password or None,
            }

        launch_args = {
            "headless": self._app_config.headless,
            "proxy": launch_proxy,
            "args": ["--disable-dev-shm-usage", "--no-sandbox"],
        }
        system_browser = self._detect_system_browser_executable()
        if system_browser is not None:
            launch_args["executable_path"] = str(system_browser)

        try:
            browser = await self._pw.chromium.launch(**launch_args)
        except PlaywrightError as exc:
            msg = str(exc)
            if "Executable doesn't exist" in msg and system_browser is None:
                raise RuntimeError(
                    "Playwright browser is missing. Install one with "
                    "`playwright install chromium`, or install Chrome/Edge and retry."
                ) from exc
            raise

        state_path = session_file(self._sessions_dir, account.account_id)
        context_kwargs = {
            "user_agent": account.user_agent,
            "viewport": {
                "width": account.viewport_width,
                "height": account.viewport_height,
            },
            "locale": account.locale,
            "timezone_id": account.timezone,
        }
        if state_path.exists():
            context_kwargs["storage_state"] = str(state_path)

        context = await browser.new_context(**context_kwargs)
        page = await context.new_page()
        return browser, context, page

    @staticmethod
    def _detect_system_browser_executable() -> Path | None:
        candidates = [
            Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
            Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
            Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
            Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        ]
        for candidate in candidates:
            if candidate.exists():
                return candidate
        return None
