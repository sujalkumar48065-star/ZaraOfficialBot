"""Telegram-channel backed document store.

This module replaces MongoDB/Motor with an in-memory document store whose
snapshots are uploaded to a private Telegram channel (the same "cloud
database" channel the current Zara bot uses).

The public objects mirror the small part of the PyMongo/Motor API that the
bot actually uses:

    from Curse.database.tgdb import SyncClient, AsyncClient

Data is written to the channel as a gzipped JSON document which is pinned.
The channel description is never modified, so the older SQLite-backed bot can
still restore its own snapshot if we ever roll back.
"""

from __future__ import annotations

import asyncio
import base64
import copy
import gzip
import json
import logging
import os
import re
import threading
import time
from datetime import date, datetime, time as dt_time, timezone
from typing import Any, Iterable

import httpx

LOGGER = logging.getLogger(__name__)

SNAPSHOT_PREFIX = "zarabot-db-"
SNAPSHOT_MARKER = "ZARA_BOT_DB_SNAPSHOT_V1"
CHANNEL_ID = int(os.getenv("TG_DB_CHANNEL_ID") or os.getenv("MESSAGE_DUMP") or 0)
BOT_TOKEN = os.getenv("BOT_TOKEN") or os.getenv("ZARA_BOT_TOKEN") or ""
SYNC_INTERVAL = max(30, int(os.getenv("TG_DB_SYNC_INTERVAL", "120")))
LOCAL_PATH = os.getenv("TG_DB_PATH", "").strip()
API_ROOT = "https://api.telegram.org"

_MISSING = object()


def _get_path(document: dict, path: str) -> Any:
    current: Any = document
    for part in path.split("."):
        if not isinstance(current, dict) or part not in current:
            return _MISSING
        current = current[part]
    return current


def _set_path(document: dict, path: str, value: Any) -> None:
    parts = path.split(".")
    current = document
    for part in parts[:-1]:
        child = current.get(part)
        if not isinstance(child, dict):
            child = {}
            current[part] = child
        current = child
    current[parts[-1]] = copy.deepcopy(value)


def _unset_path(document: dict, path: str) -> None:
    parts = path.split(".")
    current = document
    for part in parts[:-1]:
        current = current.get(part)
        if not isinstance(current, dict):
            return
    current.pop(parts[-1], None)


def _compare(value: Any, operator: str, expected: Any) -> bool:
    if operator == "$exists":
        return (value is not _MISSING) == bool(expected)
    if operator == "$ne":
        return value is _MISSING or value != expected
    if operator == "$eq":
        return value is not _MISSING and value == expected
    if operator == "$in":
        return value is not _MISSING and any(value == item for item in expected)
    if operator == "$nin":
        return value is _MISSING or all(value != item for item in expected)
    if operator == "$regex":
        if not isinstance(value, str):
            return False
        if isinstance(expected, re.Pattern):
            return bool(expected.search(value))
        return bool(re.search(str(expected), value))
    if operator == "$options":
        return True
    if value is _MISSING:
        return False
    try:
        if operator == "$gt":
            return value > expected
        if operator == "$gte":
            return value >= expected
        if operator == "$lt":
            return value < expected
        if operator == "$lte":
            return value <= expected
        if operator == "$size":
            return hasattr(value, "__len__") and len(value) == expected
        if operator == "$all":
            return isinstance(value, (list, tuple)) and all(item in value for item in expected)
        if operator == "$elemMatch":
            if not isinstance(value, (list, tuple)):
                return False
            return any(_match(item, expected) if isinstance(item, dict) else item == expected for item in value)
    except TypeError:
        return False
    return False


def _match(document: dict, query: dict | None) -> bool:
    if not query:
        return True
    for key, condition in query.items():
        if key == "$and":
            if not all(_match(document, part) for part in condition):
                return False
            continue
        if key == "$or":
            if not any(_match(document, part) for part in condition):
                return False
            continue
        if key == "$nor":
            if any(_match(document, part) for part in condition):
                return False
            continue
        if key.startswith("$"):
            continue
        value = _get_path(document, key)
        if isinstance(condition, dict) and any(str(op).startswith("$") for op in condition):
            for operator, expected in condition.items():
                if not _compare(value, operator, expected):
                    return False
        else:
            if value is _MISSING or value != condition:
                return False
    return True


def _apply_update(document: dict, update: dict, inserting: bool = False) -> bool:
    changed = False
    for operator, fields in update.items():
        if operator == "$set" or (operator == "$setOnInsert" and inserting):
            for path, value in fields.items():
                if _get_path(document, path) != value or _get_path(document, path) is _MISSING:
                    _set_path(document, path, value)
                    changed = True
        elif operator == "$unset":
            for path in fields:
                if _get_path(document, path) is not _MISSING:
                    _unset_path(document, path)
                    changed = True
        elif operator == "$inc":
            for path, value in fields.items():
                current = _get_path(document, path)
                _set_path(document, path, (0 if current is _MISSING else current) + value)
                changed = True
        elif operator == "$push":
            for path, value in fields.items():
                current = _get_path(document, path)
                if current is _MISSING:
                    current = []
                    _set_path(document, path, current)
                    current = _get_path(document, path)
                if isinstance(current, list):
                    if isinstance(value, dict) and "$each" in value:
                        items = value["$each"]
                    else:
                        items = [value]
                    for item in items:
                        current.append(copy.deepcopy(item))
                    changed = True
        elif operator == "$addToSet":
            for path, value in fields.items():
                current = _get_path(document, path)
                if current is _MISSING:
                    _set_path(document, path, [])
                    current = _get_path(document, path)
                if isinstance(current, list) and value not in current:
                    current.append(copy.deepcopy(value))
                    changed = True
        elif operator == "$pull":
            for path, value in fields.items():
                current = _get_path(document, path)
                if isinstance(current, list):
                    before = len(current)
                    current[:] = [item for item in current if item != value]
                    changed = changed or len(current) != before
        elif not operator.startswith("$"):
            # Replacement document (PyMongo does not mix this with operators).
            document.clear()
            document.update(copy.deepcopy(update))
            return True
    return changed


def _json_default(value: Any) -> Any:
    if isinstance(value, (datetime, date, dt_time)):
        return {"__tgdb_type__": "datetime", "value": value.isoformat()}
    if isinstance(value, bytes):
        return {"__tgdb_type__": "bytes", "value": base64.b64encode(value).decode("ascii")}
    if isinstance(value, set):
        return {"__tgdb_type__": "set", "value": sorted(value, key=repr)}
    if isinstance(value, tuple):
        return list(value)
    return str(value)


def _json_hook(value: dict) -> Any:
    marker = value.get("__tgdb_type__")
    if marker == "datetime":
        try:
            return datetime.fromisoformat(value["value"])
        except (TypeError, ValueError):
            return value.get("value")
    if marker == "bytes":
        try:
            return base64.b64decode(value["value"])
        except (KeyError, ValueError):
            return b""
    if marker == "set":
        return set(value.get("value") or [])
    return value


class InsertOneResult:
    def __init__(self, inserted_id: Any) -> None:
        self.inserted_id = inserted_id
        self.acknowledged = True


class UpdateResult:
    def __init__(self, matched_count: int, modified_count: int, upserted_id: Any = None) -> None:
        self.matched_count = matched_count
        self.modified_count = modified_count
        self.upserted_id = upserted_id
        self.acknowledged = True


class DeleteResult:
    def __init__(self, deleted_count: int) -> None:
        self.deleted_count = deleted_count
        self.acknowledged = True


class _BaseCollection:
    def __init__(self, database: "_BaseDatabase", name: str) -> None:
        self._database = database
        self._name = name

    @property
    def _documents(self) -> list[dict]:
        return self._database._store.collection(self._database.name, self._name)

    def _new_id(self) -> Any:
        return self._database._store.new_id()

    def _find_documents(self, query: dict | None, *, deep_copy: bool = True) -> list[dict]:
        documents = [doc for doc in self._documents if _match(doc, query)]
        return copy.deepcopy(documents) if deep_copy else documents

    def _insert_document(self, document: dict) -> Any:
        stored = copy.deepcopy(document)
        if "_id" not in stored:
            stored["_id"] = self._new_id()
        self._documents.append(stored)
        self._database._store.mark_dirty()
        return stored["_id"]

    def _update_documents(self, query: dict, update: dict, *, multi: bool, upsert: bool) -> UpdateResult:
        matched = 0
        modified = 0
        inserted_id = None
        for document in self._documents:
            if not _match(document, query):
                continue
            matched += 1
            if _apply_update(document, update):
                modified += 1
            if not multi:
                break
        if matched == 0 and upsert:
            base = {key: copy.deepcopy(value) for key, value in (query or {}).items()
                    if not key.startswith("$") and not (isinstance(value, dict) and any(str(op).startswith("$") for op in value))}
            base.pop("_id", None)
            document = {"_id": self._new_id(), **base}
            _apply_update(document, update, inserting=True)
            self._documents.append(document)
            inserted_id = document["_id"]
            modified = 1
        if modified or inserted_id is not None:
            self._database._store.mark_dirty()
        return UpdateResult(matched, modified, inserted_id)

    def _delete_documents(self, query: dict, *, multi: bool) -> int:
        kept: list[dict] = []
        deleted = 0
        for document in self._documents:
            if _match(document, query) and (multi or deleted == 0):
                deleted += 1
                continue
            kept.append(document)
        if deleted:
            self._documents[:] = kept
            self._database._store.mark_dirty()
        return deleted

    def _find_one_and_apply(self, query: dict, update: dict | None, *, upsert: bool, delete: bool) -> dict | None:
        for index, document in enumerate(self._documents):
            if not _match(document, query):
                continue
            before = copy.deepcopy(document)
            if delete:
                del self._documents[index]
                self._database._store.mark_dirty()
                return before
            if update:
                if _apply_update(document, update):
                    self._database._store.mark_dirty()
            return before
        if upsert and update is not None:
            self._update_documents(query, update, multi=False, upsert=True)
            created = self._find_documents(query, deep_copy=True)
            return created[-1] if created else None
        return None


class SyncCursor:
    def __init__(self, documents: list[dict]) -> None:
        self._documents = documents

    def __iter__(self):
        return iter(self._documents)

    def __len__(self) -> int:
        return len(self._documents)

    def __getitem__(self, item):
        return self._documents[item]

    def sort(self, key_or_list, direction=None):
        if isinstance(key_or_list, str):
            keys = [(key_or_list, 1 if direction is None else direction)]
        else:
            keys = key_or_list
        for key, order in reversed(keys):
            self._documents.sort(key=lambda doc: (_get_path(doc, key) is _MISSING, _get_path(doc, key) if _get_path(doc, key) is not _MISSING else None), reverse=order == -1)
        return self

    def limit(self, count: int):
        self._documents = self._documents[:count]
        return self

    def skip(self, count: int):
        self._documents = self._documents[count:]
        return self

    def to_list(self, length: int | None = None):
        return self._documents if length is None else self._documents[:length]


class SyncCollection(_BaseCollection):
    def insert_one(self, document: dict, *args, **kwargs) -> InsertOneResult:
        return InsertOneResult(self._insert_document(document))

    def insert_many(self, documents: Iterable[dict], *args, **kwargs) -> list[InsertOneResult]:
        return [self.insert_one(document) for document in documents]

    def find_one(self, query: dict | None = None, *args, **kwargs) -> dict | None:
        if query is None:
            query = {}
        documents = self._find_documents(query)
        return documents[0] if documents else None

    def find(self, query: dict | None = None, *args, **kwargs) -> SyncCursor:
        if query is None:
            query = {}
        cursor = SyncCursor(self._find_documents(query))
        projection = kwargs.get("projection")
        if projection:
            keep = {key for key, value in projection.items() if value}
            if keep:
                cursor._documents = [{key: doc[key] for key in keep if key in doc} for doc in cursor._documents]
        return cursor

    def count_documents(self, query: dict | None = None, *args, **kwargs) -> int:
        return len(self._find_documents(query or {}, deep_copy=False))

    def count(self, query: dict | None = None, *args, **kwargs) -> int:
        return self.count_documents(query)

    def estimated_document_count(self, *args, **kwargs) -> int:
        return len(self._documents)

    def update_one(self, query: dict, update: dict, upsert: bool = False, *args, **kwargs) -> UpdateResult:
        return self._update_documents(query, update, multi=False, upsert=upsert)

    def update_many(self, query: dict, update: dict, upsert: bool = False, *args, **kwargs) -> UpdateResult:
        return self._update_documents(query, update, multi=True, upsert=upsert)

    def replace_one(self, query: dict, replacement: dict, upsert: bool = False, *args, **kwargs) -> UpdateResult:
        for document in self._documents:
            if _match(document, query):
                replacement = copy.deepcopy(replacement)
                replacement.setdefault("_id", document.get("_id"))
                document.clear()
                document.update(replacement)
                self._database._store.mark_dirty()
                return UpdateResult(1, 1)
        if upsert:
            self._insert_document(replacement)
            return UpdateResult(0, 1, self._documents[-1]["_id"])
        return UpdateResult(0, 0)

    def delete_one(self, query: dict, *args, **kwargs) -> DeleteResult:
        return DeleteResult(self._delete_documents(query, multi=False))

    def delete_many(self, query: dict, *args, **kwargs) -> DeleteResult:
        return DeleteResult(self._delete_documents(query, multi=True))

    def find_one_and_update(self, query: dict, update: dict, upsert: bool = False, *args, **kwargs) -> dict | None:
        return self._find_one_and_apply(query, update, upsert=upsert, delete=False)

    def find_one_and_delete(self, query: dict, *args, **kwargs) -> dict | None:
        return self._find_one_and_apply(query, None, upsert=False, delete=True)

    def distinct(self, key: str, query: dict | None = None, *args, **kwargs) -> list:
        values = []
        for document in self._find_documents(query or {}, deep_copy=False):
            value = _get_path(document, key)
            if value is not _MISSING and value not in values:
                values.append(value)
        return values

    def create_index(self, *args, **kwargs):
        return None

    def drop(self, *args, **kwargs):
        self._database._store.drop_collection(self._database.name, self._name)


class AsyncCursor:
    def __init__(self, documents: list[dict]) -> None:
        self._documents = documents

    def __aiter__(self):
        self._iterator = iter(self._documents)
        return self

    async def __anext__(self):
        try:
            return next(self._iterator)
        except StopIteration:
            raise StopAsyncIteration

    def sort(self, key_or_list, direction=None):
        SyncCursor(self._documents).sort(key_or_list, direction)
        return self

    def limit(self, count: int):
        self._documents = self._documents[:count]
        return self

    def skip(self, count: int):
        self._documents = self._documents[count:]
        return self

    async def to_list(self, length: int | None = None) -> list[dict]:
        return self._documents if length is None else self._documents[:length]

    async def count(self, *args, **kwargs) -> int:
        return len(self._documents)


class AsyncCollection(_BaseCollection):
    async def insert_one(self, document: dict, *args, **kwargs) -> InsertOneResult:
        return InsertOneResult(self._insert_document(document))

    async def insert_many(self, documents: Iterable[dict], *args, **kwargs) -> list[InsertOneResult]:
        return [InsertOneResult(self._insert_document(document)) for document in documents]

    async def find_one(self, query: dict | None = None, *args, **kwargs) -> dict | None:
        if query is None:
            query = {}
        documents = self._find_documents(query)
        return documents[0] if documents else None

    def find(self, query: dict | None = None, *args, **kwargs) -> AsyncCursor:
        if query is None:
            query = {}
        return AsyncCursor(self._find_documents(query))

    async def count_documents(self, query: dict | None = None, *args, **kwargs) -> int:
        return len(self._find_documents(query or {}, deep_copy=False))

    async def count(self, query: dict | None = None, *args, **kwargs) -> int:
        return await self.count_documents(query)

    async def estimated_document_count(self, *args, **kwargs) -> int:
        return len(self._documents)

    async def update_one(self, query: dict, update: dict, upsert: bool = False, *args, **kwargs) -> UpdateResult:
        return self._update_documents(query, update, multi=False, upsert=upsert)

    async def update_many(self, query: dict, update: dict, upsert: bool = False, *args, **kwargs) -> UpdateResult:
        return self._update_documents(query, update, multi=True, upsert=upsert)

    async def replace_one(self, query: dict, replacement: dict, upsert: bool = False, *args, **kwargs) -> UpdateResult:
        return SyncCollection(self._database, self._name).replace_one(query, replacement, upsert=upsert)

    async def delete_one(self, query: dict, *args, **kwargs) -> DeleteResult:
        return DeleteResult(self._delete_documents(query, multi=False))

    async def delete_many(self, query: dict, *args, **kwargs) -> DeleteResult:
        return DeleteResult(self._delete_documents(query, multi=True))

    async def find_one_and_update(self, query: dict, update: dict, upsert: bool = False, *args, **kwargs) -> dict | None:
        return self._find_one_and_apply(query, update, upsert=upsert, delete=False)

    async def find_one_and_delete(self, query: dict, *args, **kwargs) -> dict | None:
        return self._find_one_and_apply(query, None, upsert=False, delete=True)

    async def distinct(self, key: str, query: dict | None = None, *args, **kwargs) -> list:
        return SyncCollection(self._database, self._name).distinct(key, query)

    async def create_index(self, *args, **kwargs):
        return None

    async def drop(self, *args, **kwargs):
        self._database._store.drop_collection(self._database.name, self._name)


class _BaseDatabase:
    def __init__(self, store: "TgStore", name: str) -> None:
        self._store = store
        self.name = name

    def __getitem__(self, collection: str) -> _BaseCollection:
        return self._collection_class(self, collection)

    def __getattr__(self, collection: str):
        if collection.startswith("_"):
            raise AttributeError(collection)
        return self[collection]

    def get_collection(self, name: str, *args, **kwargs):
        return self[name]


class SyncDatabase(_BaseDatabase):
    _collection_class = SyncCollection

    def command(self, command: str, *args, **kwargs) -> dict:
        if command == "dbstats":
            size = len(json.dumps(self._store.dump(), default=_json_default).encode("utf-8"))
            return {"db": self.name, "dataSize": size, "storageSize": size}
        return {"ok": 1}


class AsyncDatabase(_BaseDatabase):
    _collection_class = AsyncCollection

    async def command(self, command: str, *args, **kwargs) -> dict:
        return SyncDatabase(self._store, self.name).command(command, *args, **kwargs)


class _BaseClient:
    def __init__(self, uri: str | None = None, *args, **kwargs) -> None:
        self._store = store
        self._uri = uri or ""

    def __getitem__(self, database: str) -> _BaseDatabase:
        return self._database_class(self._store, database)

    def __getattr__(self, database: str):
        if database.startswith("_"):
            raise AttributeError(database)
        return self[database]

    def get_database(self, name: str, *args, **kwargs) -> _BaseDatabase:
        return self[name]

    def close(self) -> None:
        return None


class SyncClient(_BaseClient):
    _database_class = SyncDatabase

    @property
    def admin(self) -> SyncDatabase:
        return SyncDatabase(self._store, "admin")


class AsyncClient(_BaseClient):
    _database_class = AsyncDatabase


# Aliases so plugins that imported Motor type names keep working.
AgnosticClient = AsyncClient
AgnosticDatabase = AsyncDatabase
AgnosticCollection = AsyncCollection


class TgStore:
    """In-memory store with Telegram-channel snapshots."""

    def __init__(self) -> None:
        self._data: dict[str, dict[str, list[dict]]] = {}
        self._next_id = 1
        self._lock = threading.RLock()
        self._save_lock: asyncio.Lock | None = None
        self._task: asyncio.Task | None = None
        self._dirty = False
        self._started = False
        self._last_message_id: int | None = None
        self._last_saved = 0.0

    # ------------------------------------------------------------------ data
    def collection(self, database: str, collection: str) -> list[dict]:
        with self._lock:
            db = self._data.setdefault(database, {})
            return db.setdefault(collection, [])

    def drop_collection(self, database: str, collection: str) -> None:
        with self._lock:
            self._data.get(database, {}).pop(collection, None)
            self.mark_dirty()

    def new_id(self) -> str:
        with self._lock:
            value = f"tg{int(time.time() * 1000):x}{self._next_id:x}"
            self._next_id += 1
            return value

    def mark_dirty(self) -> None:
        self._dirty = True

    @property
    def dirty(self) -> bool:
        return self._dirty

    def dump(self) -> dict:
        with self._lock:
            return copy.deepcopy(self._data)

    def load(self, data: dict) -> None:
        with self._lock:
            self._data = copy.deepcopy(data or {})
            self._dirty = False

    # ------------------------------------------------------------- snapshots
    @property
    def enabled(self) -> bool:
        return bool(CHANNEL_ID and BOT_TOKEN)

    def _snapshot_bytes(self) -> bytes:
        payload = {
            "version": 1,
            "saved_at": datetime.now(timezone.utc).isoformat(),
            "data": self.dump(),
        }
        raw = json.dumps(payload, ensure_ascii=False, default=_json_default, separators=(",", ":")).encode("utf-8")
        return gzip.compress(raw, compresslevel=6)

    def _load_snapshot_bytes(self, raw: bytes) -> dict:
        payload = json.loads(gzip.decompress(raw).decode("utf-8"), object_hook=_json_hook)
        return payload.get("data") or {}

    async def _api(self, method: str, data: dict | None = None, files: dict | None = None) -> dict:
        url = f"{API_ROOT}/bot{BOT_TOKEN}/{method}"
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(url, data=data or {}, files=files)
        try:
            payload = response.json()
        except ValueError as exc:
            raise RuntimeError(f"Telegram API {method} returned HTTP {response.status_code}") from exc
        if not payload.get("ok"):
            raise RuntimeError(f"Telegram API {method} failed: {payload.get('description')}")
        return payload["result"]

    async def restore(self) -> dict:
        if not self.enabled:
            if LOCAL_PATH:
                return await asyncio.to_thread(self._restore_local)
            return {"status": "disabled"}
        chat = await self._api("getChat", {"chat_id": CHANNEL_ID})
        pinned = chat.get("pinned_message") or {}
        caption = pinned.get("caption") or ""
        document = pinned.get("document") or {}
        if SNAPSHOT_MARKER not in caption or not document.get("file_id"):
            LOGGER.info("No ZaraBot cloud snapshot found in channel %s yet", CHANNEL_ID)
            return {"status": "empty"}
        self._last_message_id = pinned.get("message_id")
        file_info = await self._api("getFile", {"file_id": document["file_id"]})
        file_path = file_info.get("file_path")
        if not file_path:
            raise RuntimeError("Telegram getFile returned no file_path")
        async with httpx.AsyncClient(timeout=120) as client:
            response = await client.get(f"{API_ROOT}/file/bot{BOT_TOKEN}/{file_path}")
        response.raise_for_status()
        self.load(self._load_snapshot_bytes(response.content))
        LOGGER.info(
            "Cloud database restored from channel %s: %s databases, %s documents",
            CHANNEL_ID,
            len(self._data),
            sum(len(items) for db in self._data.values() for items in db.values()),
        )
        return {"status": "restored"}

    def _restore_local(self) -> dict:
        try:
            with open(LOCAL_PATH, "rb") as handle:
                self.load(self._load_snapshot_bytes(handle.read()))
            return {"status": "restored"}
        except FileNotFoundError:
            return {"status": "empty"}
        except Exception as exc:  # noqa: BLE001
            LOGGER.warning("Local database restore failed: %s", exc)
            return {"status": "failed"}

    async def flush(self) -> dict:
        if not self._dirty:
            return {"status": "clean"}
        if self._save_lock is None:
            self._save_lock = asyncio.Lock()
        async with self._save_lock:
            if not self._dirty:
                return {"status": "clean"}
            raw = await asyncio.to_thread(self._snapshot_bytes)
            if not self.enabled:
                if LOCAL_PATH:
                    await asyncio.to_thread(self._save_local, raw)
                    self._dirty = False
                    return {"status": "saved-local"}
                return {"status": "disabled"}
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            filename = f"{SNAPSHOT_PREFIX}{stamp}.json.gz"
            result = await self._api(
                "sendDocument",
                {
                    "chat_id": CHANNEL_ID,
                    "caption": f"{SNAPSHOT_MARKER} {stamp}",
                    "disable_notification": "true",
                },
                {"document": (filename, raw, "application/gzip")},
            )
            self._dirty = False
            message_id = result.get("message_id")
            try:
                await self._api(
                    "pinChatMessage",
                    {
                        "chat_id": CHANNEL_ID,
                        "message_id": message_id,
                        "disable_notification": "true",
                    },
                )
            except Exception as exc:  # noqa: BLE001
                LOGGER.warning("Could not pin cloud snapshot: %s", exc)
            old_message_id = self._last_message_id
            self._last_message_id = message_id
            if old_message_id and old_message_id != message_id:
                try:
                    await self._api(
                        "deleteMessage",
                        {"chat_id": CHANNEL_ID, "message_id": old_message_id},
                    )
                except Exception as exc:  # noqa: BLE001
                    LOGGER.debug("Could not delete previous cloud snapshot: %s", exc)
            self._last_saved = time.time()
            LOGGER.info("Cloud database snapshot uploaded (%s bytes)", len(raw))
            return {"status": "saved"}

    def _save_local(self, raw: bytes) -> None:
        if not LOCAL_PATH:
            return
        os.makedirs(os.path.dirname(os.path.abspath(LOCAL_PATH)) or ".", exist_ok=True)
        tmp = LOCAL_PATH + ".tmp"
        with open(tmp, "wb") as handle:
            handle.write(raw)
        os.replace(tmp, LOCAL_PATH)

    # --------------------------------------------------------------- startup
    async def startup(self) -> None:
        if self._started:
            return
        self._started = True
        if not self.enabled and not LOCAL_PATH:
            LOGGER.warning(
                "Telegram cloud database is disabled (set MESSAGE_DUMP or TG_DB_CHANNEL_ID); "
                "data will only live in memory"
            )
            return
        last_error: Exception | None = None
        for attempt in range(1, 4):
            try:
                result = await self.restore()
                LOGGER.info("Cloud database startup restore: %s", result)
                last_error = None
                break
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                LOGGER.warning("Cloud database restore attempt %s failed: %s", attempt, exc)
                await asyncio.sleep(min(5 * attempt, 15))
        if last_error is not None:
            LOGGER.error("Cloud database restore failed; starting with an empty store")
        self._task = asyncio.create_task(self._sync_loop())

    async def _sync_loop(self) -> None:
        while True:
            try:
                await asyncio.sleep(SYNC_INTERVAL)
                await self.flush()
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                LOGGER.warning("Cloud database sync failed: %s", exc)

    async def shutdown(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        try:
            await self.flush()
        except Exception as exc:  # noqa: BLE001
            LOGGER.warning("Cloud database final save failed: %s", exc)


store = TgStore()
