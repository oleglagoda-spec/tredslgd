from __future__ import annotations

from pathlib import Path

from control_center.models import AccountConfig, AppConfig, ProxyConfig
from control_center.orchestration.scheduler import TaskScheduler
from control_center.services.platform_gateway import BrowserGateway


async def run_accounts_batch(
    app_cfg: AppConfig,
    accounts: list[AccountConfig],
    proxies: dict[str, ProxyConfig],
    sessions_dir: Path,
) -> list[str]:
    scheduler = TaskScheduler(max_concurrent=app_cfg.max_concurrent_accounts)

    async with BrowserGateway(app_cfg=app_cfg, sessions_dir=sessions_dir) as gateway:
        async def run_one(account: AccountConfig) -> str:
            proxy = proxies.get(account.proxy_name) if account.proxy_name else None
            return await gateway.run_account_once(account, proxy)

        return await scheduler.run_all(accounts, run_one)
