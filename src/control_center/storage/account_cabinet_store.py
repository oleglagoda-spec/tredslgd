from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class CabinetPaths:
    root: Path
    media_dir: Path
    captions_dir: Path
    instructions_dir: Path


class AccountCabinetStore:
    def __init__(self, db_path: Path, cabinets_root: Path) -> None:
        self.db_path = db_path
        self.cabinets_root = cabinets_root
        self._db: dict[str, Any] = {"accounts": []}
        self._load()

    def _load(self) -> None:
        if self.db_path.exists():
            self._db = json.loads(self.db_path.read_text(encoding="utf-8"))
            if "accounts" not in self._db:
                self._db["accounts"] = []
        else:
            self._persist()

    def _persist(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.db_path.write_text(
            json.dumps(self._db, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def sync_from_config_ids(self, account_ids: list[str]) -> None:
        existing_by_id = {item["id"]: item for item in self._db["accounts"]}
        merged: list[dict[str, Any]] = []
        for account_id in account_ids:
            if account_id in existing_by_id:
                merged.append(self._normalize_account(existing_by_id[account_id]))
            else:
                merged.append(self._new_account(account_id))

        for account in merged:
            self._ensure_folders(account["id"])

        self._db["accounts"] = merged
        self._persist()

    def list_accounts(self) -> list[dict[str, Any]]:
        return list(self._db["accounts"])

    def get_account(self, account_id: str) -> dict[str, Any]:
        for item in self._db["accounts"]:
            if item["id"] == account_id:
                return item
        raise KeyError(f"Account '{account_id}' not found")

    def remove_account(self, account_id: str) -> bool:
        before = len(self._db["accounts"])
        self._db["accounts"] = [
            item for item in self._db["accounts"] if item.get("id") != account_id
        ]
        if len(self._db["accounts"]) == before:
            return False

        cabinet_root = self.cabinets_root / account_id
        if cabinet_root.exists():
            shutil.rmtree(cabinet_root, ignore_errors=True)
        self._persist()
        return True

    def mark_connected(self, account_id: str, value: bool = True) -> None:
        item = self.get_account(account_id)
        item["connected"] = value
        item["dashboard"]["last_update"] = datetime.utcnow().isoformat()
        self._persist()

    def set_session_state_file(self, account_id: str, source_path: Path) -> Path:
        destination = self.cabinets_root / account_id / "session_state.json"
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_path, destination)
        item = self.get_account(account_id)
        item["session_state_file"] = str(destination)
        item["dashboard"]["last_update"] = datetime.utcnow().isoformat()
        self._persist()
        return destination

    def set_proxy_profile(
        self,
        account_id: str,
        *,
        enabled: bool,
        server: str,
        username: str,
        password: str,
    ) -> None:
        item = self.get_account(account_id)
        item["connection_profile"] = {
            "enabled": bool(enabled),
            "server": server.strip(),
            "username": username.strip(),
            "password": password.strip(),
        }
        item["dashboard"]["last_update"] = datetime.utcnow().isoformat()
        self._persist()

    def get_proxy_profile(self, account_id: str) -> dict[str, Any]:
        item = self.get_account(account_id)
        profile = item.get("connection_profile", {})
        return {
            "enabled": bool(profile.get("enabled", False)),
            "server": str(profile.get("server", "")),
            "username": str(profile.get("username", "")),
            "password": str(profile.get("password", "")),
        }

    def set_neurocomment_filters(
        self,
        account_id: str,
        *,
        min_likes: int,
        min_comments: int,
    ) -> None:
        item = self.get_account(account_id)
        item["neurocomment_filters"] = {
            "min_likes": max(0, int(min_likes)),
            "min_comments": max(0, int(min_comments)),
        }
        item["dashboard"]["last_update"] = datetime.utcnow().isoformat()
        self._persist()

    def get_neurocomment_filters(self, account_id: str) -> dict[str, int]:
        item = self.get_account(account_id)
        raw = item.get("neurocomment_filters", {})
        return {
            "min_likes": max(0, int(raw.get("min_likes", 0))),
            "min_comments": max(0, int(raw.get("min_comments", 0))),
        }

    def append_media_file(self, account_id: str, source_path: Path) -> Path:
        paths = self._ensure_folders(account_id)
        destination = paths.media_dir / source_path.name
        shutil.copy2(source_path, destination)
        item = self.get_account(account_id)
        item["media_files"].append(str(destination))
        item["dashboard"]["last_update"] = datetime.utcnow().isoformat()
        self._persist()
        return destination

    def append_captions_file(self, account_id: str, source_path: Path) -> Path:
        paths = self._ensure_folders(account_id)
        destination = paths.captions_dir / source_path.name
        shutil.copy2(source_path, destination)
        item = self.get_account(account_id)
        item["captions_files"].append(str(destination))
        item["dashboard"]["last_update"] = datetime.utcnow().isoformat()
        self._persist()
        return destination

    def set_tone_file(self, account_id: str, source_path: Path) -> Path:
        paths = self._ensure_folders(account_id)
        destination = paths.instructions_dir / source_path.name
        shutil.copy2(source_path, destination)
        item = self.get_account(account_id)
        item["tone_of_voice_file"] = str(destination)
        item["dashboard"]["last_update"] = datetime.utcnow().isoformat()
        self._persist()
        return destination

    def add_schedule(self, account_id: str, at_time: str, llm_task: str) -> None:
        item = self.get_account(account_id)
        item["schedules"].append(
            {
                "time": at_time,
                "task": llm_task,
                "enabled": True,
                "created_at": datetime.utcnow().isoformat(),
            }
        )
        item["dashboard"]["scheduled_posts"] = len(item["schedules"])
        self._append_metric_point(item)
        self._persist()

    def _new_account(self, account_id: str) -> dict[str, Any]:
        return {
            "id": account_id,
            "connected": False,
            "session_state_file": "",
            "connection_profile": {
                "enabled": False,
                "server": "",
                "username": "",
                "password": "",
            },
            "media_files": [],
            "captions_files": [],
            "tone_of_voice_file": "",
            "schedules": [],
            "neurocomment_filters": {
                "min_likes": 0,
                "min_comments": 0,
            },
            "dashboard": {
                "posts_total": 0,
                "scheduled_posts": 0,
                "published_today": 0,
                "failed_jobs": 0,
                "last_update": "",
                "performance_points": [0, 0, 0, 0, 0, 0, 0],
            },
        }

    def _normalize_account(self, account: dict[str, Any]) -> dict[str, Any]:
        account.setdefault("connected", False)
        account.setdefault("session_state_file", "")
        account.setdefault("media_files", [])
        account.setdefault("captions_files", [])
        account.setdefault("tone_of_voice_file", "")
        account.setdefault("schedules", [])
        account.setdefault(
            "neurocomment_filters",
            {
                "min_likes": 0,
                "min_comments": 0,
            },
        )
        account.setdefault(
            "connection_profile",
            {
                "enabled": False,
                "server": "",
                "username": "",
                "password": "",
            },
        )
        account.setdefault(
            "dashboard",
            {
                "posts_total": 0,
                "scheduled_posts": 0,
                "published_today": 0,
                "failed_jobs": 0,
                "last_update": "",
                "performance_points": [0, 0, 0, 0, 0, 0, 0],
            },
        )
        return account

    def _ensure_folders(self, account_id: str) -> CabinetPaths:
        root = self.cabinets_root / account_id
        media_dir = root / "media"
        captions_dir = root / "captions"
        instructions_dir = root / "instructions"
        media_dir.mkdir(parents=True, exist_ok=True)
        captions_dir.mkdir(parents=True, exist_ok=True)
        instructions_dir.mkdir(parents=True, exist_ok=True)
        return CabinetPaths(
            root=root,
            media_dir=media_dir,
            captions_dir=captions_dir,
            instructions_dir=instructions_dir,
        )

    def _append_metric_point(self, account: dict[str, Any]) -> None:
        points = account["dashboard"]["performance_points"]
        value = account["dashboard"]["scheduled_posts"] - account["dashboard"]["failed_jobs"]
        points.append(max(0, value))
        if len(points) > 14:
            del points[0]
