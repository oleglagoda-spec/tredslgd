from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Tuple

import yaml

from control_center.models import AccountConfig, AppConfig, ProxyConfig


def load_config(
    config_path: Path,
) -> Tuple[AppConfig, List[AccountConfig], Dict[str, ProxyConfig]]:
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))

    app_raw = raw["app"]
    app_cfg = AppConfig(
        headless=bool(app_raw.get("headless", True)),
        max_concurrent_accounts=int(app_raw.get("max_concurrent_accounts", 4)),
        llm_provider=str(app_raw.get("llm_provider", "openrouter")),
        llm_api_url=str(
            app_raw.get(
                "llm_api_url",
                "https://openrouter.ai/api/v1/chat/completions",
            )
        ),
        llm_model=str(app_raw.get("llm_model", "openrouter/free")),
        threads_url=str(app_raw.get("threads_url", "https://www.threads.net/")),
        interactive_login_seconds=int(app_raw.get("interactive_login_seconds", 90)),
        oauth_continue_selector=str(
            app_raw.get("oauth_continue_selector", "text=Continue with External Provider")
        ),
        oauth_login_success_selector=str(
            app_raw.get("oauth_login_success_selector", "")
        ),
        oauth_popup_timeout_ms=int(app_raw.get("oauth_popup_timeout_ms", 15000)),
        oauth_settle_timeout_ms=int(app_raw.get("oauth_settle_timeout_ms", 15000)),
    )

    accounts: List[AccountConfig] = []
    for item in raw.get("accounts", []):
        accounts.append(
            AccountConfig(
                account_id=str(item["id"]),
                user_agent=str(item["user_agent"]),
                viewport_width=int(item["viewport_width"]),
                viewport_height=int(item["viewport_height"]),
                locale=str(item.get("locale", "en-US")),
                timezone=str(item.get("timezone", "UTC")),
                proxy_name=item.get("proxy_name"),
            )
        )

    proxies: Dict[str, ProxyConfig] = {}
    for name, item in raw.get("proxies", {}).items():
        proxies[name] = ProxyConfig(
            name=name,
            server=str(item["server"]),
            username=str(item.get("username", "")),
            password=str(item.get("password", "")),
        )

    return app_cfg, accounts, proxies


def add_account_to_config(config_path: Path, account: dict[str, Any]) -> None:
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    accounts = raw.setdefault("accounts", [])

    account_id = str(account["id"])
    if any(str(item.get("id")) == account_id for item in accounts):
        raise ValueError(f"Account '{account_id}' already exists in config.")

    accounts.append(
        {
            "id": account_id,
            "user_agent": str(account["user_agent"]),
            "viewport_width": int(account["viewport_width"]),
            "viewport_height": int(account["viewport_height"]),
            "locale": str(account.get("locale", "en-US")),
            "timezone": str(account.get("timezone", "UTC")),
            "proxy_name": account.get("proxy_name"),
        }
    )

    config_path.write_text(
        yaml.safe_dump(raw, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )


def remove_account_from_config(config_path: Path, account_id: str) -> bool:
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    accounts = raw.setdefault("accounts", [])
    before = len(accounts)
    accounts = [item for item in accounts if str(item.get("id")) != str(account_id)]
    raw["accounts"] = accounts

    if len(accounts) == before:
        return False

    config_path.write_text(
        yaml.safe_dump(raw, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    return True
