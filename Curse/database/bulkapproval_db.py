"""Persistence for the hidden Bulk Approval feature.

Collections:
* ``bulkapproval_settings`` – per-group gap (5/10s) and DM toggle.
* ``bulkapproval_requests`` – pending join requests learned from Telegram
  ``chat_join_request`` updates (bots cannot list pending requests via API).
* ``bulkapproval_jobs`` – latest job progress/result, used for restart recovery.
"""

from threading import RLock
from time import time

from Curse.database import MongoDB
from Curse.utils.bulk_approval import (
    DEFAULT_DM_ENABLED,
    DEFAULT_GAP_SECONDS,
    normalize_dm_enabled,
    normalize_gap,
)

INSERTION_LOCK = RLock()


class BulkSettings(MongoDB):
    """Per-chat settings for Bulk Approval."""

    db_name = "bulkapproval_settings"

    def __init__(self) -> None:
        super().__init__(self.db_name)

    def get(self, chat_id: int) -> dict:
        with INSERTION_LOCK:
            current = self.find_one({"chat_id": chat_id})
        if not current:
            return {
                "chat_id": chat_id,
                "gap_seconds": DEFAULT_GAP_SECONDS,
                "dm_enabled": DEFAULT_DM_ENABLED,
            }
        return {
            "chat_id": chat_id,
            "gap_seconds": normalize_gap(current.get("gap_seconds")),
            "dm_enabled": normalize_dm_enabled(current.get("dm_enabled")),
        }

    def _ensure(self, chat_id: int) -> None:
        current = self.find_one({"chat_id": chat_id})
        if not current:
            self.insert_one(
                {
                    "chat_id": chat_id,
                    "gap_seconds": DEFAULT_GAP_SECONDS,
                    "dm_enabled": DEFAULT_DM_ENABLED,
                    "updated_at": time(),
                }
            )

    def set_gap(self, chat_id: int, gap_seconds) -> int:
        gap = normalize_gap(gap_seconds)
        with INSERTION_LOCK:
            self._ensure(chat_id)
            self.update({"chat_id": chat_id}, {"gap_seconds": gap, "updated_at": time()})
        return gap

    def set_dm(self, chat_id: int, enabled) -> bool:
        value = normalize_dm_enabled(enabled)
        with INSERTION_LOCK:
            self._ensure(chat_id)
            self.update({"chat_id": chat_id}, {"dm_enabled": value, "updated_at": time()})
        return value


class BulkPending(MongoDB):
    """Tracked pending join requests, one row per (chat_id, user_id)."""

    db_name = "bulkapproval_requests"

    def __init__(self) -> None:
        super().__init__(self.db_name)

    def add(self, chat_id: int, user_id: int, requested_at=None) -> None:
        timestamp = float(requested_at if requested_at is not None else time())
        with INSERTION_LOCK:
            current = self.find_one({"chat_id": chat_id, "user_id": user_id})
            if current:
                self.update(
                    {"chat_id": chat_id, "user_id": user_id},
                    {"requested_at": timestamp},
                )
            else:
                self.insert_one(
                    {
                        "chat_id": chat_id,
                        "user_id": user_id,
                        "requested_at": timestamp,
                        "created_at": time(),
                    }
                )

    def remove(self, chat_id: int, user_id: int) -> bool:
        with INSERTION_LOCK:
            current = self.find_one({"chat_id": chat_id, "user_id": user_id})
            if not current:
                return False
            self.delete_one({"chat_id": chat_id, "user_id": user_id})
            return True

    def has(self, chat_id: int, user_id: int) -> bool:
        with INSERTION_LOCK:
            return bool(self.find_one({"chat_id": chat_id, "user_id": user_id}))

    def count_pending(self, chat_id: int) -> int:
        with INSERTION_LOCK:
            return int(self.count({"chat_id": chat_id}))

    def list_pending(self, chat_id: int) -> list[dict]:
        with INSERTION_LOCK:
            rows = list(self.find_all({"chat_id": chat_id}))
        rows.sort(
            key=lambda row: (
                float(row.get("requested_at") or 0),
                int(row.get("user_id") or 0),
            )
        )
        return rows


class BulkJobs(MongoDB):
    """Latest Bulk Approval job record per chat."""

    db_name = "bulkapproval_jobs"

    def __init__(self) -> None:
        super().__init__(self.db_name)

    def get(self, chat_id: int):
        with INSERTION_LOCK:
            current = self.find_one({"chat_id": chat_id})
        return dict(current) if current else None

    def save(self, record: dict) -> dict:
        chat_id = record.get("chat_id")
        if chat_id is None:
            raise ValueError("BulkJobs.save requires chat_id")
        data = {
            key: value
            for key, value in dict(record).items()
            if key not in {"_id", "chat_id"}
        }
        data.setdefault("updated_at", time())
        with INSERTION_LOCK:
            current = self.find_one({"chat_id": chat_id})
            if current:
                self.update({"chat_id": chat_id}, data)
            else:
                self.insert_one({"chat_id": chat_id, **data})
        return data

    def mark_interrupted(self, chat_id: int):
        with INSERTION_LOCK:
            current = self.find_one({"chat_id": chat_id})
            if current and current.get("status") == "running":
                self.update(
                    {"chat_id": chat_id},
                    {
                        "status": "interrupted",
                        "note": "Interrupted by bot restart",
                        "updated_at": time(),
                    },
                )
                current = self.find_one({"chat_id": chat_id})
        return dict(current) if current else None
