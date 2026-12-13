import asyncio
import importlib.util
from datetime import datetime, timezone
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "Curse" / "database" / "tgdb.py"
spec = importlib.util.spec_from_file_location("tgdb_under_test", MODULE_PATH)
tgdb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tgdb)


def fresh_store():
    tgdb.store.load({})
    tgdb.store._dirty = False
    return tgdb.store


def test_sync_crud_and_upsert():
    store = fresh_store()
    users = tgdb.SyncClient("tgdb")["zara"]["users"]

    result = users.insert_one({"user_id": 7, "name": "A", "flags": {"banned": False}})
    assert result.inserted_id
    assert users.count_documents({}) == 1
    assert users.find_one({"user_id": 7})["name"] == "A"

    users.update_one({"user_id": 7}, {"$set": {"name": "B"}})
    assert users.find_one({"user_id": 7})["name"] == "B"

    users.update_one({"user_id": 9}, {"$set": {"name": "C"}}, upsert=True)
    assert users.find_one({"user_id": 9})["name"] == "C"

    users.update_one({"user_id": 7}, {"$set": {"flags.banned": True}})
    assert users.find_one({"flags.banned": True})["user_id"] == 7

    users.delete_many({"user_id": 7})
    assert users.count_documents({}) == 1
    assert store.dirty is True


def test_query_operators_and_cursor():
    store = fresh_store()
    chats = tgdb.SyncClient("tgdb")["zara"]["chats"]
    for chat_id, name in [(-1001, "a"), (-1002, "b"), (-1003, "c")]:
        chats.insert_one({"chat_id": chat_id, "name": name, "rules": "hello" if chat_id != -1003 else ""})

    found = list(chats.find({"chat_id": {"$lt": 0}}).sort("chat_id", 1))
    assert [doc["chat_id"] for doc in found] == [-1003, -1002, -1001]
    assert chats.count_documents({"rules": {"$regex": ".*"}}) == 3  # Mongo .* also matches ""
    assert chats.find_one({"chat_id": {"$gt": -1002}})["chat_id"] == -1001
    assert chats.find_one({"name": {"$in": ["a", "z"]}})["name"] == "a"
    assert chats.distinct("name") == ["a", "b", "c"]


def test_async_facade():
    fresh_store()
    collection = tgdb.AsyncClient("tgdb")["zara"]["notes"]

    async def scenario():
        await collection.insert_one({"chat_id": 1, "note": "x"})
        await collection.insert_one({"chat_id": 1, "note": "y"})
        await collection.update_one({"chat_id": 2}, {"$set": {"note": "z"}}, upsert=True)

        cursor = collection.find({"chat_id": 1})
        documents = await cursor.to_list(length=10)
        assert len(documents) == 2

        streamed = [doc async for doc in collection.find({"chat_id": 1})]
        assert len(streamed) == 2

        updated = await collection.find_one_and_update(
            {"chat_id": 2}, {"$set": {"note": "zz"}}, upsert=True
        )
        assert updated["note"] == "z"
        assert (await collection.find_one({"chat_id": 2}))["note"] == "zz"

        deleted = await collection.find_one_and_delete({"chat_id": 2})
        assert deleted["chat_id"] == 2
        assert await collection.count_documents({}) == 2

    asyncio.run(scenario())


def test_snapshot_roundtrip_preserves_datetimes_and_flags():
    store = fresh_store()
    collection = tgdb.SyncClient("tgdb")["zara"]["gbans"]
    moment = datetime(2026, 12, 13, 10, 30, tzinfo=timezone.utc)
    collection.insert_one({"_id": 5, "time": moment, "reason": "spam", "nested": {"ok": True}})
    raw = store._snapshot_bytes()
    restored = tgdb.TgStore()
    restored.load(restored._load_snapshot_bytes(raw))
    document = tgdb.SyncClient("tgdb")["zara"]["gbans"].find_one({"_id": 5})
    assert document["time"] == moment
    assert document["nested"]["ok"] is True
