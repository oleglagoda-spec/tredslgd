from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class ProxyConfig:
    name: str
    server: str
    username: str = ""
    password: str = ""


@dataclass(slots=True)
class AccountConfig:
    account_id: str
    user_agent: str
    viewport_width: int
    viewport_height: int
    locale: str = "en-US"
    timezone: str = "UTC"
    proxy_name: str | None = None


@dataclass(slots=True)
class AppConfig:
    headless: bool
    max_concurrent_accounts: int
    llm_provider: str
    llm_api_url: str
    llm_model: str
    threads_url: str
    interactive_login_seconds: int
    oauth_continue_selector: str
    oauth_login_success_selector: str
    oauth_popup_timeout_ms: int
    oauth_settle_timeout_ms: int
