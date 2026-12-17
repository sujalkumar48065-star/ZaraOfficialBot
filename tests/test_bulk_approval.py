"""Hidden Bulk Approval feature: utils, persistence, plugin and hooks."""

import ast
import asyncio
import importlib.util
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# lightweight stubs so the real modules can be imported without Telegram
# ---------------------------------------------------------------------------


class FakeButton:
    def __init__(self, text=None, callback_data=None, url=None, **kwargs):
        self.text = text
        self.callback_data = callback_data
        self.url = url
        self.extra = kwargs


class FakeMarkup:
    def __init__(self, inline_keyboard=None):
        self.inline_keyboard = inline_keyboard or []


class RPCError(Exception):
    pass


class FloodWait(RPCError):
    def __init__(self, value=0):
        self.value = value
        super().__init__(f"FLOOD_WAIT_{value}")


class MessageNotModified(RPCError):
    pass


class UserNotParticipant(RPCError):
    pass


class FilterMarker:
    def __and__(self, other):
        return self

    def __or__(self, other):
        return self


class StopPropagation(Exception):
    pass


class FakeCMS:
    OWNER = "owner"
    ADMINISTRATOR = "administrator"
    MEMBER = "member"
    RESTRICTED = "restricted"
    LEFT = "left"
    BANNED = "banned"


class FakeChatType:
    GROUP = "group"
    SUPERGROUP = "supergroup"
    PRIVATE = "private"
    CHANNEL = "channel"


pyrogram = types.ModuleType("pyrogram")
pyrogram.StopPropagation = StopPropagation
pyrogram.filters = types.SimpleNamespace(
    regex=lambda pattern: FilterMarker(),
    group=FilterMarker(),
    all=FilterMarker(),
)
pyrogram_errors = types.ModuleType("pyrogram.errors")
pyrogram_errors.RPCError = RPCError
pyrogram_errors.FloodWait = FloodWait
pyrogram_errors.MessageNotModified = MessageNotModified
pyrogram_errors.UserNotParticipant = UserNotParticipant
pyrogram_enums = types.ModuleType("pyrogram.enums")
pyrogram_enums.ChatMemberStatus = FakeCMS
pyrogram_enums.ChatType = FakeChatType
pyrogram_types = types.ModuleType("pyrogram.types")
pyrogram_types.CallbackQuery = object
pyrogram_types.ChatJoinRequest = object
pyrogram_types.ChatMemberUpdated = object
pyrogram_types.InlineKeyboardButton = FakeButton
pyrogram_types.InlineKeyboardMarkup = FakeMarkup
pyrogram_types.Message = object
pyrogram.errors = pyrogram_errors
pyrogram.enums = pyrogram_enums
pyrogram.types = pyrogram_types
sys.modules["pyrogram"] = pyrogram
sys.modules["pyrogram.errors"] = pyrogram_errors
sys.modules["pyrogram.enums"] = pyrogram_enums
sys.modules["pyrogram.types"] = pyrogram_types

LOGGER = types.SimpleNamespace(
    info=lambda *a, **k: None,
    warning=lambda *a, **k: None,
    error=lambda *a, **k: None,
    exception=lambda *a, **k: None,
)


class FakeApp:
    def __init__(self):
        self.registrations = []

    def _collect(self, kind, filters_arg, group):
        def decorator(func):
            self.registrations.append((kind, filters_arg, group, func))
            return func

        return decorator

    def on_chat_join_request(self, filters=None, group=0):
        return self._collect("chat_join_request", filters, group)

    def on_chat_member_updated(self, filters=None, group=0):
        return self._collect("chat_member_updated", filters, group)

    def on_message(self, filters=None, group=0):
        return self._collect("message", filters, group)

    def on_callback_query(self, filters=None, group=0):
        return self._collect("callback_query", filters, group)


class CommandFilter(FilterMarker):
    def __init__(self, commands):
        self.commands = list(commands)


def command(commands):
    return CommandFilter(commands)


fake_app = FakeApp()

curse = types.ModuleType("Curse")
curse.LOGGER = LOGGER
curse.HELP_COMMANDS = {}
curse_utils = types.ModuleType("Curse.utils")
curse_utils.__path__ = []
curse.utils = curse_utils
sys.modules["Curse"] = curse
sys.modules["Curse.utils"] = curse_utils


def _load(name, relative_path):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


core = _load("bulk_approval_core_under_test", "Curse/utils/bulk_approval.py")
sys.modules["Curse.utils.bulk_approval"] = core
curse_utils.bulk_approval = core

tgdb = _load("bulk_tgdb_under_test", "Curse/database/tgdb.py")
_tgdb_client = tgdb.SyncClient("zara_main")
_tgdb_db = _tgdb_client["zara_main"]


class MongoDB:
    """Same wrapper as Curse/database/__init__.py, backed by test tgdb."""

    def __init__(self, collection):
        self.collection = _tgdb_db[collection]

    def insert_one(self, document):
        return repr(self.collection.insert_one(document).inserted_id)

    def find_one(self, query):
        result = self.collection.find_one(query)
        return result if result else False

    def find_all(self, query=None):
        return list(self.collection.find(query or {}))

    def count(self, query=None):
        return self.collection.count_documents(query or {})

    def delete_one(self, query):
        self.collection.delete_many(query)
        return self.collection.count_documents({})

    def update(self, query, update):
        result = self.collection.update_one(query, {"$set": update})
        return result.modified_count, self.collection.find_one(query)


curse_db_module = types.ModuleType("Curse.database")
curse_db_module.MongoDB = MongoDB
curse_db_module.tgdb = tgdb
curse.database = curse_db_module
sys.modules["Curse.database"] = curse_db_module

db_mod = _load(
    "bulkapproval_db_under_test", "Curse/database/bulkapproval_db.py"
)
sys.modules["Curse.database.bulkapproval_db"] = db_mod
curse_db_module.bulkapproval_db = db_mod

vars_module = types.ModuleType("Curse.vars")
vars_module.Config = types.SimpleNamespace(BOT_USERNAME="Meee_Zarabot")
curse.vars = vars_module
sys.modules["Curse.vars"] = vars_module

bot_class = types.ModuleType("Curse.bot_class")
bot_class.app = fake_app
curse.bot_class = bot_class
sys.modules["Curse.bot_class"] = bot_class

custom_filters = types.ModuleType("Curse.utils.custom_filters")
custom_filters.command = command
custom_filters.admin_filter = FilterMarker()
custom_filters.auto_join_filter = FilterMarker()
curse.utils.custom_filters = custom_filters
sys.modules["Curse.utils.custom_filters"] = custom_filters

supports = types.ModuleType("Curse.supports")
supports.get_support_staff = lambda: []
curse.supports = supports
sys.modules["Curse.supports"] = supports

autojoin_db = types.ModuleType("Curse.database.autojoin_db")


class FakeAUTOJOIN:
    mode = "manual"
    requests = {}

    def get_autojoin(self, chat):
        return self.requests.get(chat, self.mode)

    def update_join_type(self, chat, mode):
        self.requests[chat] = mode

    def remove_autojoin(self, chat):
        self.requests.pop(chat, None)


autojoin_db.AUTOJOIN = FakeAUTOJOIN
sys.modules["Curse.database.autojoin_db"] = autojoin_db

plugin = _load(
    "bulk_approval_plugin_under_test", "Curse/plugins/bulk_approval.py"
)


@pytest.fixture(autouse=True)
def reset_state():
    tgdb.store.load({})
    tgdb.store._dirty = False
    plugin.REGISTRY._jobs.clear()
    plugin._JOB_RUNTIME.clear()
    FakeAUTOJOIN.requests.clear()
    FakeAUTOJOIN.mode = "manual"
    yield


# ---------------------------------------------------------------------------
# test doubles for plugin handlers
# ---------------------------------------------------------------------------


class FakeChat:
    def __init__(self, chat_id=-1001, title="Zara Cave", chat_type=None):
        self.id = chat_id
        self.title = title
        self.type = chat_type or FakeChatType.SUPERGROUP


class FakeMember:
    def __init__(self, status, can_invite_users=True, privileges_present=True):
        self.status = status
        self.privileges = (
            types.SimpleNamespace(can_invite_users=can_invite_users)
            if privileges_present
            else None
        )


class FakeMessage:
    def __init__(self, chat, user_id=1, text="/bulkrequest"):
        self.chat = chat
        self.from_user = types.SimpleNamespace(id=user_id, is_bot=False)
        self.text = text
        self.replies = []

    async def reply_text(self, text, **kwargs):
        self.replies.append(types.SimpleNamespace(text=text, **kwargs))
        return self.replies[-1]


class FakeCallbackQuery:
    def __init__(self, data, chat, user_id=1, message_id=50):
        self.data = data
        self.from_user = types.SimpleNamespace(id=user_id, is_bot=False)
        self.message = types.SimpleNamespace(chat=chat, id=message_id)
        self.answers = []

    async def answer(self, text=None, show_alert=False):
        self.answers.append((text, show_alert))


class FakeClient:
    def __init__(self, bot_id=999, username="Meee_Zarabot"):
        self.me = types.SimpleNamespace(id=bot_id, username=username)
        self.bot_id = bot_id
        self.members = {}
        self.approve_errors = {}
        self.send_errors = {}
        self.approvals = []
        self.approved_members = set()
        self.sent = []
        self.dm_attempts = []
        self.order = []
        self.edits = []
        self.get_member_calls = []

    def set_member(self, chat_id, user_id, member):
        self.members[(chat_id, user_id)] = member

    def set_admin(self, chat_id, user_id=1, **kwargs):
        self.members[(chat_id, user_id)] = FakeMember(FakeCMS.OWNER, **kwargs)

    def set_bot_admin(self, chat_id, can_invite_users=True, status=FakeCMS.ADMINISTRATOR):
        self.members[(chat_id, self.bot_id)] = FakeMember(
            status, can_invite_users=can_invite_users
        )

    async def get_me(self):
        return self.me

    async def get_chat_member(self, chat_id, user_id):
        self.get_member_calls.append((chat_id, user_id))
        member = self.members.get((chat_id, user_id))
        if member is None:
            if user_id in self.approved_members:
                return FakeMember(FakeCMS.MEMBER)
            raise UserNotParticipant()
        if isinstance(member, Exception):
            raise member
        return member

    async def approve_chat_join_request(self, chat_id, user_id):
        self.order.append(("approve", user_id))
        errors = self.approve_errors.get(user_id)
        if errors:
            error = errors.pop(0)
            if error is not None:
                raise error
        self.approvals.append(user_id)
        self.approved_members.add(user_id)
        self.members[(chat_id, user_id)] = FakeMember(FakeCMS.MEMBER)
        return True

    async def decline_chat_join_request(self, chat_id, user_id):
        self.order.append(("decline", user_id))
        return True

    async def send_message(self, user_id, text, reply_markup=None, **kwargs):
        self.order.append(("dm", user_id))
        self.dm_attempts.append(
            {"user_id": user_id, "text": text, "reply_markup": reply_markup}
        )
        errors = self.send_errors.get(user_id)
        if errors:
            error = errors.pop(0)
            if error is not None:
                raise error
        self.sent.append({"user_id": user_id, "text": text, "reply_markup": reply_markup})
        return types.SimpleNamespace(id=len(self.sent) + 100)

    async def edit_message_text(
        self,
        chat_id,
        message_id,
        text,
        parse_mode=None,
        disable_web_page_preview=None,
        reply_markup=None,
        **kwargs,
    ):
        self.edits.append(
            {
                "chat_id": chat_id,
                "message_id": message_id,
                "text": text,
                "reply_markup": reply_markup,
            }
        )

    async def get_users(self, user_id):
        return types.SimpleNamespace(id=user_id, mention=f"User{user_id}")


def _flat_buttons(markup):
    return [button for row in markup.inline_keyboard for button in row]


def _button_labels(markup):
    return [[button.text for button in row] for row in markup.inline_keyboard]


def _make_group(chat_id=-1001, title="Zara Cave", user_id=1):
    chat = FakeChat(chat_id=chat_id, title=title)
    client = FakeClient()
    client.set_admin(chat_id, user_id)
    client.set_bot_admin(chat_id)
    return client, chat


async def _command(client, chat, user_id=1):
    message = FakeMessage(chat, user_id=user_id)
    with pytest.raises(StopPropagation):
        await plugin.bulkrequest_command(client, message)
    return message


async def _callback(client, chat, data, user_id=1):
    query = FakeCallbackQuery(data, chat, user_id=user_id)
    with pytest.raises(StopPropagation):
        await plugin.bulkapproval_callback(client, query)
    return query


def _core_patch(monkeypatch, waits=None, wrapper=None):
    waits = waits if waits is not None else []
    real = core.process_pending_requests

    async def default_wrapper(state, pending, **kwargs):
        async def wait(seconds):
            waits.append(seconds)
            return True

        kwargs["wait"] = wait
        return await real(state, pending, **kwargs)

    target = wrapper or default_wrapper
    monkeypatch.setattr(plugin, "process_pending_requests", target)
    return waits


async def _start_and_wait(client, chat, user_id=1):
    query = await _callback(client, chat, "bulkapproval:start", user_id=user_id)
    assert any(text == "Approval started." for text, _ in query.answers)
    runtime = plugin._JOB_RUNTIME.get(chat.id)
    assert runtime and runtime["task"] is not None
    task = runtime["task"]
    await task
    return query


# ---------------------------------------------------------------------------
# core logic
# ---------------------------------------------------------------------------


def test_welcome_message_deep_link_and_defaults():
    assert core.normalize_gap(None) == 5
    assert core.normalize_gap("10") == 10
    assert core.normalize_gap("7") == 5
    assert core.normalize_dm_enabled(False) is False
    assert core.normalize_dm_enabled("true") is True
    assert core.normalize_dm_enabled("off") is False
    assert (
        core.welcome_message("Zara Cave")
        == "Your request was approved in Zara Cave! 🎉\n"
        "Something interesting is waiting for you. ✨"
    )
    assert core.WELCOME_BUTTON_TEXT == "✦ TAP AND SEE MAGIC ✦"
    assert core.bot_deep_link("@Meee_Zarabot") == (
        "https://t.me/Meee_Zarabot?start=group_welcome"
    )
    assert core.WELCOME_START_PARAM == "group_welcome"


def test_panel_layout_only_main_elements_and_selection():
    settings = {"gap": 5, "dm": False}
    rows = core.panel_rows(settings["gap"], settings["dm"])
    assert len(rows) == 4
    assert rows[0][0]["text"] == "✅ 5 Seconds"
    assert rows[0][0]["callback_data"] == "bulkapproval:gap:5"
    assert rows[0][1]["text"] == "10 Seconds"
    assert rows[0][1]["callback_data"] == "bulkapproval:gap:10"
    assert rows[1][0]["text"] == "DM MESSAGE"
    assert rows[1][1]["text"] == "❌ OFF"
    assert rows[1][1]["callback_data"] == "bulkapproval:dm"
    assert rows[2][0]["text"] == "🔄 Refresh"
    assert rows[3] == [
        {"text": "START APPROVAL", "callback_data": "bulkapproval:start"}
    ]
    selected = core.panel_rows(10, True)
    assert selected[0][0]["text"] == "5 Seconds"
    assert selected[0][1]["text"] == "✅ 10 Seconds"
    assert selected[1][1]["text"] == "✅ ON"

    text = core.panel_text("A <B> & C", 3)
    assert "Total Pending Requests: <b>3</b>" in text
    assert "A &lt;B&gt; &amp; C" in text
    assert core.running_panel_rows() == [
        [{"text": "CANCEL", "callback_data": "bulkapproval:cancel"}]
    ]


def test_core_process_sequential_order_gap_dm_after_approval():
    pending = [{"user_id": 11}, {"user_id": 12}]
    events = []
    waits = []
    active_pending = {11, 12}
    members = set()

    async def wait(seconds):
        waits.append(seconds)
        events.append(("wait", seconds))
        return True

    async def is_member(uid):
        events.append(("member-check", uid))
        return uid in members

    async def approve(uid):
        events.append(("approve", uid))
        members.add(uid)

    def remove(uid):
        events.append(("remove", uid))
        active_pending.discard(uid)

    async def welcome(uid):
        events.append(("welcome", uid))
        return True

    state = core.JobState(1, gap_seconds=10, dm_enabled=True)
    result = asyncio.run(
        core.process_pending_requests(
            state,
            pending,
            is_cancelled=lambda: False,
            wait=wait,
            is_pending=lambda uid: uid in active_pending,
            is_member=is_member,
            approve=approve,
            remove_pending=remove,
            send_welcome=welcome,
        )
    )
    assert result.status == "completed"
    assert result.approved == 2
    assert result.processed == 2
    assert result.dm_sent == 2
    assert waits == [10]
    assert events == [
        ("member-check", 11),
        ("approve", 11),
        ("remove", 11),
        ("welcome", 11),
        ("wait", 10),
        ("member-check", 12),
        ("approve", 12),
        ("remove", 12),
        ("welcome", 12),
    ]
    # Approval always precedes the welcome DM, and every second approval waits.
    assert events.index(("approve", 11)) < events.index(("welcome", 11))
    assert events.index(("approve", 12)) < events.index(("welcome", 12))


def test_core_process_skips_stale_and_existing_members_gap_between_approvals():
    pending = [{"user_id": 3}, {"user_id": 2}, {"user_id": 1}]
    waits = []
    active_pending = {2, 3}  # 1 is no longer tracked
    members = {2}
    approved = []
    removed = []

    async def wait(seconds):
        waits.append(seconds)
        return True

    async def is_member(uid):
        return uid in members

    async def approve(uid):
        approved.append(uid)
        members.add(uid)

    async def welcome(uid):
        return True

    state = core.JobState(1, gap_seconds=5, dm_enabled=True)
    asyncio.run(
        core.process_pending_requests(
            state,
            pending,
            is_cancelled=lambda: False,
            wait=wait,
            is_pending=lambda uid: uid in active_pending,
            is_member=is_member,
            approve=approve,
            remove_pending=removed.append,
            send_welcome=welcome,
        )
    )
    assert approved == [3]
    assert removed == [3, 2]
    assert state.skipped == 2
    assert state.approved == 1
    assert state.processed == 3
    assert state.dm_sent == 1
    assert waits == [5]


def test_core_handles_floodwait_skip_ineligible_permanent_without_retry():
    pending = [{"user_id": 11}, {"user_id": 12}, {"user_id": 13}, {"user_id": 14}]

    class UserAlreadyParticipant(Exception):
        pass

    class UserIsBlocked(Exception):
        pass

    errors = {
        11: [FloodWait(2), None],
        12: [UserAlreadyParticipant("USER_ALREADY_PARTICIPANT")],
        13: [UserIsBlocked("USER_IS_BLOCKED")],
    }
    attempts = []
    waits = []
    removed = []
    welcomed = []

    async def wait(seconds):
        waits.append(seconds)
        return True

    async def approve(uid):
        attempts.append(uid)
        queue = errors.get(uid)
        if queue:
            error = queue.pop(0)
            if error is not None:
                raise error

    async def welcome(uid):
        welcomed.append(uid)
        return True

    state = core.JobState(1, gap_seconds=5, dm_enabled=True)
    asyncio.run(
        core.process_pending_requests(
            state,
            pending,
            is_cancelled=lambda: False,
            wait=wait,
            is_pending=lambda uid: True,
            is_member=lambda uid: _false(),
            approve=approve,
            remove_pending=removed.append,
            send_welcome=welcome,
        )
    )
    assert state.status == "completed"
    assert attempts == [11, 11, 12, 13, 14]
    assert welcomed == [11, 14]
    assert state.approved == 2
    assert state.skipped == 1
    assert state.failed == 1
    assert state.processed == 4
    assert state.dm_sent == 2
    # FloodWait(2) waits 3s; the gap 5s applies once between approvals.
    assert waits == [3, 5]
    assert removed == [11, 12, 13, 14]


async def _false():
    return False


def test_core_temporary_and_unknown_errors_retry_then_preserve_pending():
    for error in (TimeoutError("network down"), _GenericBadRequest("UNKNOWN_NEW_CODE")):
        attempts = []
        waits = []
        removed = []

        async def wait(seconds):
            waits.append(seconds)
            return True

        async def approve(uid):
            attempts.append(uid)
            raise error

        state = core.JobState(1, gap_seconds=5)
        asyncio.run(
            core.process_pending_requests(
                state,
                [{"user_id": 21}, {"user_id": 22}],
                is_cancelled=lambda: False,
                wait=wait,
                is_pending=lambda uid: True,
                is_member=lambda uid: _false(),
                approve=approve,
                remove_pending=removed.append,
            )
        )
        assert state.status == "error"
        assert state.approved == 0
        assert state.processed == 0
        assert state.error == core.TEMPORARY_ERROR_MESSAGE
        assert attempts == [21, 21, 21]
        assert waits == [2, 4]
        assert removed == []


class _GenericBadRequest(Exception):
    pass


def test_core_fatal_chat_error_stops_and_preserves_untouched_requests():
    class ChatAdminRequired(Exception):
        pass

    pending = [{"user_id": 31}, {"user_id": 32}, {"user_id": 33}]
    attempts = []
    removed = []
    waits = []
    errors = {32: ChatAdminRequired("CHAT_ADMIN_REQUIRED")}

    async def wait(seconds):
        waits.append(seconds)
        return True

    async def approve(uid):
        attempts.append(uid)
        if uid in errors:
            raise errors[uid]

    state = core.JobState(1, gap_seconds=10)
    asyncio.run(
        core.process_pending_requests(
            state,
            pending,
            is_cancelled=lambda: False,
            wait=wait,
            is_pending=lambda uid: True,
            is_member=lambda uid: _false(),
            approve=approve,
            remove_pending=removed.append,
        )
    )
    assert state.status == "error"
    assert state.error == core.FATAL_CHAT_MESSAGE
    assert attempts == [31, 32]
    assert removed == [31]
    assert waits == [10]
    assert state.approved == 1
    assert state.processed == 1


def test_core_cancellation_is_safe_and_keeps_remaining_requests():
    pending = [{"user_id": 41}, {"user_id": 42}]
    cancelled = False
    attempts = []
    removed = []

    async def wait(seconds):
        nonlocal cancelled
        cancelled = True
        return False

    async def approve(uid):
        attempts.append(uid)

    state = core.JobState(1, gap_seconds=5)
    asyncio.run(
        core.process_pending_requests(
            state,
            pending,
            is_cancelled=lambda: cancelled,
            wait=wait,
            is_pending=lambda uid: True,
            is_member=lambda uid: _false(),
            approve=approve,
            remove_pending=removed.append,
        )
    )
    assert state.status == "cancelled"
    assert state.note == "Cancelled"
    assert attempts == [41]
    assert removed == [41]
    assert state.processed == 1
    assert state.approved == 1

    cancelled = True
    state2 = core.JobState(1, gap_seconds=5)
    attempts2 = []
    asyncio.run(
        core.process_pending_requests(
            state2,
            pending,
            is_cancelled=lambda: True,
            wait=wait,
            is_pending=lambda uid: True,
            is_member=lambda uid: _false(),
            approve=lambda uid: _record(attempts2, uid),
            remove_pending=removed.append,
        )
    )
    assert state2.status == "cancelled"
    assert attempts2 == []


async def _record(items, value):
    items.append(value)


def test_core_error_classification_and_registry_and_job_roundtrip():
    class ChatAdminRequired(Exception):
        pass

    class UserAlreadyParticipant(Exception):
        pass

    class UserIsBlocked(Exception):
        pass

    class BadRequest(Exception):
        pass

    assert core.classify_join_error(FloodWait(5)) == "flood"
    assert core.classify_join_error(UserAlreadyParticipant("x")) == "already_participant"
    assert core.classify_join_error(BadRequest("HIDE_REQUESTER_MISSING")) == "no_longer_pending"
    assert core.classify_join_error(BadRequest("USER_NOT_PARTICIPANT")) == "no_longer_pending"
    assert core.classify_join_error(ChatAdminRequired("CHAT_ADMIN_REQUIRED")) == "fatal_chat"
    assert core.classify_join_error(UserIsBlocked("USER_IS_BLOCKED")) == "permanent_user"
    assert core.classify_join_error(BadRequest("USER_ID_INVALID")) == "permanent_user"
    assert core.classify_join_error(TimeoutError("x")) == "temporary"
    assert core.classify_join_error(BadRequest("SOMETHING_ELSE")) == "unknown"

    registry = core.BulkJobRegistry()
    first = core.JobState(10, total=2)
    second = core.JobState(10, total=2)
    assert registry.try_start(first) is True
    assert registry.try_start(second) is False
    assert registry.is_running(10) is True
    assert registry.finish(10, second) is False
    assert registry.is_running(10) is True
    assert registry.finish(10, first) is True
    assert registry.get(10) is None
    assert registry.try_start(second) is True

    state = core.JobState(
        10,
        total=4,
        gap_seconds=10,
        dm_enabled=True,
        approved=2,
        processed=3,
        dm_sent=1,
    )
    restored = core.JobState.from_record(state.to_record())
    assert restored.to_record() == state.to_record()


# ---------------------------------------------------------------------------
# persistence
# ---------------------------------------------------------------------------


def test_db_settings_defaults_persistence_and_isolation():
    settings = db_mod.BulkSettings()
    assert settings.get(-1001) == {
        "chat_id": -1001,
        "gap_seconds": 5,
        "dm_enabled": False,
    }
    assert settings.set_gap(-1001, 10) == 10
    assert settings.set_dm(-1001, True) is True
    assert settings.set_gap(-1001, 999) == 5  # invalid value falls back to 5
    assert settings.set_gap(-1001, 10) == 10

    fresh = db_mod.BulkSettings()
    assert fresh.get(-1001)["gap_seconds"] == 10
    assert fresh.get(-1001)["dm_enabled"] is True
    assert fresh.get(-1002)["gap_seconds"] == 5
    assert fresh.get(-1002)["dm_enabled"] is False


def test_db_pending_tracking_count_accuracy_order_and_removal():
    pending = db_mod.BulkPending()
    pending.add(-1001, 20, requested_at=200)
    pending.add(-1001, 10, requested_at=100)
    pending.add(-1001, 10, requested_at=150)  # duplicate update, not extra row
    pending.add(-1002, 30, requested_at=50)
    assert pending.count_pending(-1001) == 2
    assert pending.count_pending(-1002) == 1
    assert pending.has(-1001, 10) is True
    rows = pending.list_pending(-1001)
    assert [row["user_id"] for row in rows] == [10, 20]
    assert rows[0]["requested_at"] == 150
    assert pending.remove(-1001, 10) is True
    assert pending.remove(-1001, 10) is False
    assert pending.count_pending(-1001) == 1
    assert pending.count_pending(-1002) == 1


def test_db_jobs_recovery_and_snapshot_roundtrip():
    state = core.JobState(
        -1001, total=3, gap_seconds=10, dm_enabled=True, started_by=1
    )
    jobs = db_mod.BulkJobs()
    jobs.save(state.to_record())
    record = jobs.get(-1001)
    assert record["status"] == "running"
    assert record["gap_seconds"] == 10

    interrupted = jobs.mark_interrupted(-1001)
    assert interrupted["status"] == "interrupted"
    assert interrupted["processed"] == 0

    completed = state.to_record()
    completed.update(status="completed", approved=3, processed=3)
    jobs.save(completed)
    assert jobs.mark_interrupted(-1001)["status"] == "completed"

    db_mod.BulkSettings().set_gap(-1001, 10)
    db_mod.BulkPending().add(-1001, 501, requested_at=1)
    snapshot = tgdb.store.dump()
    tgdb.store.load(snapshot)
    assert db_mod.BulkSettings().get(-1001)["gap_seconds"] == 10
    assert db_mod.BulkPending().count_pending(-1001) == 1
    assert db_mod.BulkJobs().get(-1001)["status"] == "completed"


# ---------------------------------------------------------------------------
# plugin: hidden registration and panel
# ---------------------------------------------------------------------------


def test_hidden_command_registration_and_not_in_help_or_menu_commands():
    assert not hasattr(plugin, "__PLUGIN__")
    assert not hasattr(plugin, "__HELP__")

    audit = _load("bulk_audit_under_test", "scripts/audit_commands.py")
    row = audit.audit_file(ROOT / "Curse" / "plugins" / "bulk_approval.py")
    assert row["commands"] == ["bulkrequest"]
    assert row["help"] == ""
    assert "syntax_error" not in row

    registrations = fake_app.registrations
    # The repo imports the Client subclass (``app``) rather than an instance;
    # Pyrogram only attaches handlers when a filter is passed positionally.
    assert all(r[1] is not None for r in registrations)
    messages = [
        r for r in registrations if r[0] == "message" and isinstance(r[1], CommandFilter)
    ]
    assert [(r[1].commands, r[2]) for r in messages] == [(["bulkrequest"], -10)]
    assert any(
        r[0] == "chat_join_request" and r[2] == -10 for r in registrations
    )
    assert any(
        r[0] == "chat_member_updated" and r[2] == -10 for r in registrations
    )
    callbacks = [r for r in registrations if r[0] == "callback_query"]
    assert len(callbacks) == 1 and callbacks[0][2] == -10

    bot_class_src = (ROOT / "Curse" / "bot_class.py").read_text(encoding="utf-8")
    assert "bulkrequest" not in bot_class_src.lower()
    start_src = (ROOT / "Curse" / "utils" / "start_utils.py").read_text(encoding="utf-8")
    assert "bulkrequest" not in start_src.lower()
    help_src = (ROOT / "Curse" / "plugins" / "starter.py").read_text(encoding="utf-8")
    assert "bulkrequest" not in help_src.lower()


def test_command_panel_dynamic_pending_count_defaults_and_validation():
    client, chat = _make_group(-1001, "Zara <Cave> & Co")
    db_mod.BulkPending().add(chat.id, 501)
    db_mod.BulkPending().add(chat.id, 502)

    message = asyncio.run(_command(client, chat))
    reply = message.replies[-1]
    assert "Total Pending Requests: <b>2</b>" in reply.text
    assert "Zara &lt;Cave&gt; &amp; Co" in reply.text
    assert reply.parse_mode == "HTML"
    labels = _button_labels(reply.reply_markup)
    assert labels == [
        ["✅ 5 Seconds", "10 Seconds"],
        ["DM MESSAGE", "❌ OFF"],
        ["🔄 Refresh"],
        ["START APPROVAL"],
    ]

    db_mod.BulkPending().add(chat.id, 503)
    refreshed = asyncio.run(_command(client, chat))
    assert "Total Pending Requests: <b>3</b>" in refreshed.replies[-1].text

    q = asyncio.run(_callback(client, chat, "bulkapproval:refresh"))
    assert ("Refreshed.", False) in q.answers
    assert "Total Pending Requests: <b>3</b>" in client.edits[-1]["text"]

    private_chat = FakeChat(-1001, "Private", chat_type=FakeChatType.PRIVATE)
    private_message = FakeMessage(private_chat, user_id=1)
    with pytest.raises(StopPropagation):
        asyncio.run(plugin.bulkrequest_command(client, private_message))
    assert "inside the group" in private_message.replies[-1].text

    non_admin = FakeMessage(chat, user_id=777)
    with pytest.raises(StopPropagation):
        asyncio.run(plugin.bulkrequest_command(client, non_admin))
    assert non_admin.replies[-1].text == "Only group admins can use this command."

    client.members[(chat.id, client.bot_id)] = FakeMember(FakeCMS.MEMBER)
    denied = asyncio.run(_command(client, chat))
    assert denied.replies[-1].text.startswith("I need to be an administrator")
    assert "Total Pending Requests" not in denied.replies[-1].text


def test_settings_callbacks_persist_and_block_while_running(monkeypatch):
    client, chat = _make_group(-1001)
    q = asyncio.run(_callback(client, chat, "bulkapproval:gap:10"))
    assert ("Approval gap set to 10 seconds.", False) in q.answers
    assert db_mod.BulkSettings().get(chat.id)["gap_seconds"] == 10
    assert "✅ 10 Seconds" in [
        button.text for button in _flat_buttons(client.edits[-1]["reply_markup"])
    ]

    q = asyncio.run(_callback(client, chat, "bulkapproval:dm"))
    assert ("DM message ON.", False) in q.answers
    assert db_mod.BulkSettings().get(chat.id)["dm_enabled"] is True
    assert "✅ ON" in [
        button.text for button in _flat_buttons(client.edits[-1]["reply_markup"])
    ]

    bad = asyncio.run(_callback(client, chat, "bulkapproval:gap:7"))
    assert ("Invalid approval gap.", True) in bad.answers
    assert db_mod.BulkSettings().get(chat.id)["gap_seconds"] == 10

    label = asyncio.run(_callback(client, chat, "bulkapproval:dm_label"))
    assert label.answers == [(None, False)]

    # A fresh panel open reads the persisted settings.
    message = asyncio.run(_command(client, chat))
    labels = _button_labels(message.replies[-1].reply_markup)
    assert labels[0] == ["5 Seconds", "✅ 10 Seconds"]
    assert labels[1] == ["DM MESSAGE", "✅ ON"]

    # While a job is running, settings callbacks are rejected.
    db_mod.BulkPending().add(chat.id, 601)
    gate = asyncio.Event()
    started = asyncio.Event()

    async def gated_wrapper(state, pending, **kwargs):
        started.set()
        await gate.wait()
        state.status = "cancelled"
        state.note = "Cancelled"
        on_progress = kwargs.get("on_progress")
        if on_progress is not None:
            await on_progress(state)
        return state

    _core_patch(monkeypatch, wrapper=gated_wrapper)

    async def scenario():
        start = await _callback(client, chat, "bulkapproval:start")
        assert any(text == "Approval started." for text, _ in start.answers)
        await asyncio.wait_for(started.wait(), timeout=1)
        runtime = plugin._JOB_RUNTIME[chat.id]
        task = runtime["task"]

        blocked = await _callback(client, chat, "bulkapproval:gap:5")
        assert ("Settings cannot be changed while approval is running.", True) in blocked.answers
        assert db_mod.BulkSettings().get(chat.id)["gap_seconds"] == 10

        running_open = await _command(client, chat)
        assert "BULK APPROVAL — RUNNING" in running_open.replies[-1].text
        labels = _button_labels(running_open.replies[-1].reply_markup)
        assert labels == [["CANCEL"]]

        gate.set()
        await task

    asyncio.run(scenario())


def test_start_validation_no_pending_and_bot_rights():
    client, chat = _make_group(-1001)

    q = asyncio.run(_callback(client, chat, "bulkapproval:start"))
    assert ("No pending join requests to approve.", True) in q.answers
    assert plugin.REGISTRY.get(chat.id) is None
    assert db_mod.BulkJobs().get(chat.id) is None

    db_mod.BulkPending().add(chat.id, 501)
    client.set_bot_admin(chat.id, can_invite_users=False)
    q = asyncio.run(_callback(client, chat, "bulkapproval:start"))
    assert (
        "I need the Invite Users administrator permission to approve join requests.",
        True,
    ) in q.answers
    assert plugin.REGISTRY.get(chat.id) is None
    assert db_mod.BulkPending().count_pending(chat.id) == 1

    client.set_bot_admin(chat.id, can_invite_users=True, status=FakeCMS.MEMBER)
    q = asyncio.run(
        _callback(client, FakeChat(-1001), "bulkapproval:start", user_id=1)
    )
    assert (
        "I need to be an administrator in this group with the Invite Users permission to approve join requests.",
        True,
    ) in q.answers

    # Owner bot is allowed even though Telegram omits admin privileges.
    client.members[(chat.id, client.bot_id)] = FakeMember(
        FakeCMS.OWNER, privileges_present=False
    )
    ok, reason = asyncio.run(plugin._bot_can_approve(client, chat.id))
    assert ok is True and reason == ""

    non_admin = asyncio.run(_callback(client, chat, "bulkapproval:refresh", user_id=777))
    assert ("Only group admins can use this panel.", True) in non_admin.answers


def test_start_approval_success_welcome_dm_exact_existing_vs_unstarted(monkeypatch):
    client, chat = _make_group(-1001, "Zara Cave")
    db_mod.BulkPending().add(chat.id, 501, requested_at=1)
    db_mod.BulkPending().add(chat.id, 502, requested_at=2)
    db_mod.BulkSettings().set_gap(chat.id, 10)
    db_mod.BulkSettings().set_dm(chat.id, True)

    # 501 has an existing bot chat; 502 never started the bot.
    class PeerIdInvalid(RPCError):
        pass

    client.send_errors[502] = [PeerIdInvalid("PEER_ID_INVALID")]
    waits = _core_patch(monkeypatch)

    async def scenario():
        await _start_and_wait(client, chat)
        await asyncio.sleep(0)

    asyncio.run(scenario())

    assert client.approvals == [501, 502]
    assert db_mod.BulkPending().count_pending(chat.id) == 0
    assert waits == [10]
    assert client.order == [
        ("approve", 501),
        ("dm", 501),
        ("approve", 502),
        ("dm", 502),
    ]
    assert len(client.sent) == 1
    sent = client.sent[0]
    assert sent["user_id"] == 501
    assert sent["text"] == (
        "Your request was approved in Zara Cave! 🎉\n"
        "Something interesting is waiting for you. ✨"
    )
    buttons = _flat_buttons(sent["reply_markup"])
    assert [button.text for button in buttons] == ["✦ TAP AND SEE MAGIC ✦"]
    assert [button.url for button in buttons] == [
        "https://t.me/Meee_Zarabot?start=group_welcome"
    ]

    record = db_mod.BulkJobs().get(chat.id)
    assert record["status"] == "completed"
    assert record["processed"] == 2
    assert record["approved"] == 2
    assert record["dm_sent"] == 1
    assert record["dm_skipped"] == 1
    assert record["gap_seconds"] == 10
    assert record["dm_enabled"] is True
    assert "Total Pending Requests: <b>0</b>" in client.edits[-1]["text"]
    assert "Last run: Completed" in client.edits[-1]["text"]


def test_dm_off_default_sends_no_welcome_and_never_pre_dm(monkeypatch):
    client, chat = _make_group(-1001, "Zara Cave")
    db_mod.BulkPending().add(chat.id, 701)
    _core_patch(monkeypatch)

    asyncio.run(_start_and_wait(client, chat))

    assert client.approvals == [701]
    assert client.dm_attempts == []
    record = db_mod.BulkJobs().get(chat.id)
    assert record["dm_enabled"] is False
    assert record["approved"] == 1
    assert record["dm_sent"] == 0

    # No code path accesses the unavailable ChatJoinRequest.user_chat_id.
    for relative in (
        "Curse/plugins/bulk_approval.py",
        "Curse/utils/bulk_approval.py",
        "Curse/database/bulkapproval_db.py",
    ):
        tree = ast.parse((ROOT / relative).read_text(encoding="utf-8"))
        assert not any(
            isinstance(node, ast.Attribute) and node.attr == "user_chat_id"
            for node in ast.walk(tree)
        )
    join_request_type = type("ChatJoinRequestStub", (), {})
    assert not hasattr(join_request_type(), "user_chat_id")


def test_tracking_join_requests_and_member_join_cleanup():
    client, chat = _make_group(-1001)
    join_event = types.SimpleNamespace(
        from_user=types.SimpleNamespace(id=801),
        chat=chat,
        date=types.SimpleNamespace(timestamp=lambda: 1234.0),
    )
    asyncio.run(plugin.track_join_request(client, join_event))
    assert db_mod.BulkPending().has(chat.id, 801) is True
    row = db_mod.BulkPending().list_pending(chat.id)[0]
    assert row["requested_at"] == 1234.0

    member_event = types.SimpleNamespace(
        chat=chat,
        new_chat_member=types.SimpleNamespace(
            user=types.SimpleNamespace(id=801),
            status=FakeCMS.MEMBER,
            is_member=True,
        ),
    )
    asyncio.run(plugin.sync_member_joined(client, member_event))
    assert db_mod.BulkPending().has(chat.id, 801) is False


def test_duplicate_start_prevention_and_single_job(monkeypatch):
    client, chat = _make_group(-1001)
    db_mod.BulkPending().add(chat.id, 901, requested_at=1)
    db_mod.BulkPending().add(chat.id, 902, requested_at=2)

    gate = asyncio.Event()
    started = asyncio.Event()
    calls = []
    real = core.process_pending_requests

    async def gated_process(state, pending, **kwargs):
        calls.append([row["user_id"] for row in pending])
        started.set()
        await gate.wait()

        async def wait(seconds):
            return True

        kwargs["wait"] = wait
        return await real(state, pending, **kwargs)

    monkeypatch.setattr(plugin, "process_pending_requests", gated_process)

    async def scenario():
        first = await _callback(client, chat, "bulkapproval:start")
        assert any(text == "Approval started." for text, _ in first.answers)
        await asyncio.wait_for(started.wait(), timeout=1)
        task = plugin._JOB_RUNTIME[chat.id]["task"]

        second = await _callback(client, chat, "bulkapproval:start")
        assert (
            "An approval task is already running in this group.",
            True,
        ) in second.answers
        assert len(calls) == 1

        gate.set()
        await task

    asyncio.run(scenario())
    assert calls == [[901, 902]]
    assert client.approvals == [901, 902]
    assert plugin.REGISTRY.get(chat.id) is None
    assert db_mod.BulkJobs().get(chat.id)["status"] == "completed"
    # A new job is allowed after the previous one finishes.
    db_mod.BulkPending().add(chat.id, 903)
    _core_patch(monkeypatch)
    asyncio.run(_start_and_wait(client, chat))
    assert client.approvals == [901, 902, 903]


def test_plugin_floodwait_skip_and_lost_permission_error(monkeypatch):
    client, chat = _make_group(-1001)
    db_mod.BulkPending().add(chat.id, 1001, requested_at=1)
    db_mod.BulkPending().add(chat.id, 1002, requested_at=2)
    db_mod.BulkPending().add(chat.id, 1003, requested_at=3)
    db_mod.BulkPending().add(chat.id, 1004, requested_at=4)

    class UserAlreadyParticipant(Exception):
        pass

    class ChatAdminRequired(Exception):
        pass

    client.approve_errors[1001] = [FloodWait(3), None]
    client.approve_errors[1002] = [
        UserAlreadyParticipant("USER_ALREADY_PARTICIPANT")
    ]
    client.approve_errors[1003] = [ChatAdminRequired("CHAT_ADMIN_REQUIRED")]
    waits = _core_patch(monkeypatch)

    asyncio.run(_start_and_wait(client, chat))

    assert client.approvals == [1001]
    # 1001 removed after approval, 1002 skipped/removed, 1003 fatal not
    # completed and 1004 untouched: both remain tracked for recovery.
    remaining = [row["user_id"] for row in db_mod.BulkPending().list_pending(chat.id)]
    assert remaining == [1003, 1004]
    assert waits == [4, 5]
    record = db_mod.BulkJobs().get(chat.id)
    assert record["status"] == "error"
    assert record["error"] == core.FATAL_CHAT_MESSAGE
    assert record["approved"] == 1
    assert record["skipped"] == 1
    assert record["processed"] == 2
    assert "Last run: Stopped" in client.edits[-1]["text"]


def test_plugin_cancel_callback_requests_safe_cancellation(monkeypatch):
    client, chat = _make_group(-1001)
    db_mod.BulkPending().add(chat.id, 1101)
    gate = asyncio.Event()
    started = asyncio.Event()

    async def waiting_process(state, pending, **kwargs):
        started.set()
        await gate.wait()
        state.status = "cancelled"
        state.note = "Cancelled"
        on_progress = kwargs.get("on_progress")
        if on_progress is not None:
            await on_progress(state)
        return state

    monkeypatch.setattr(plugin, "process_pending_requests", waiting_process)

    async def scenario():
        start = await _callback(client, chat, "bulkapproval:start")
        assert any(text == "Approval started." for text, _ in start.answers)
        await asyncio.wait_for(started.wait(), timeout=1)
        runtime = plugin._JOB_RUNTIME[chat.id]
        task = runtime["task"]

        cancel = await _callback(client, chat, "bulkapproval:cancel")
        assert ("Cancellation requested.", False) in cancel.answers
        assert runtime["cancel"].is_set() is True
        assert "Cancellation requested..." in client.edits[-1]["text"]

        gate.set()
        await task
        assert plugin.REGISTRY.get(chat.id) is None
        assert db_mod.BulkPending().has(chat.id, 1101) is True

    asyncio.run(scenario())


def test_restart_recovery_marks_stale_job_and_resumes_remaining(monkeypatch):
    client, chat = _make_group(-1001)
    db_mod.BulkPending().add(chat.id, 1202, requested_at=2)
    stale = core.JobState(
        chat.id,
        total=2,
        gap_seconds=5,
        dm_enabled=False,
        processed=1,
        approved=1,
        status="running",
    )
    db_mod.BulkJobs().save(stale.to_record())

    # Simulate a fresh process after restart: in-memory registry is empty.
    plugin.REGISTRY._jobs.clear()
    plugin._JOB_RUNTIME.clear()

    message = asyncio.run(_command(client, chat))
    reply = message.replies[-1]
    assert "Total Pending Requests: <b>1</b>" in reply.text
    assert "Interrupted by restart" in reply.text
    recovered = db_mod.BulkJobs().get(chat.id)
    assert recovered["status"] == "interrupted"
    assert recovered["approved"] == 1

    _core_patch(monkeypatch)
    asyncio.run(_start_and_wait(client, chat))
    assert client.approvals == [1202]
    assert db_mod.BulkPending().count_pending(chat.id) == 0
    assert db_mod.BulkJobs().get(chat.id)["status"] == "completed"


# ---------------------------------------------------------------------------
# existing auto_join plugin integration
# ---------------------------------------------------------------------------


def test_auto_join_hooks_clear_tracked_pending_requests():
    saved_modules = dict(sys.modules)
    saved_registrations = list(fake_app.registrations)
    try:
        sys.modules.update(
            {
                "pyrogram": pyrogram,
                "pyrogram.errors": pyrogram_errors,
                "pyrogram.enums": pyrogram_enums,
                "pyrogram.types": pyrogram_types,
                "Curse": curse,
                "Curse.utils": curse_utils,
                "Curse.database": curse_db_module,
                "Curse.database.bulkapproval_db": db_mod,
                "Curse.database.autojoin_db": autojoin_db,
                "Curse.vars": vars_module,
                "Curse.bot_class": bot_class,
                "Curse.utils.custom_filters": custom_filters,
                "Curse.supports": supports,
                "Curse.utils.bulk_approval": core,
            }
        )
        auto_join = _load(
            "auto_join_plugin_under_test", "Curse/plugins/auto_join.py"
        )
        source = (ROOT / "Curse" / "plugins" / "auto_join.py").read_text(
            encoding="utf-8"
        )
        assert source.count("_clear_bulk_pending(") >= 4  # helper + approve/decline

        client, chat = _make_group(-1001)
        db_mod.BulkPending().add(chat.id, 1301)
        auto_join._clear_bulk_pending(chat.id, 1301)
        assert db_mod.BulkPending().has(chat.id, 1301) is False

        # Auto-mode approval clears the pending tracker as well.
        db_mod.BulkPending().add(chat.id, 1302)
        FakeAUTOJOIN.mode = "auto"
        join_event = types.SimpleNamespace(
            from_user=types.SimpleNamespace(id=1302, mention="User1302"),
            chat=chat,
        )
        asyncio.run(auto_join.join_request_handler(client, join_event))
        assert 1302 in client.approvals
        assert db_mod.BulkPending().has(chat.id, 1302) is False

        # Manual decline also clears the pending tracker.
        db_mod.BulkPending().add(chat.id, 1303)
        admin_chat = types.SimpleNamespace(id=chat.id, title=chat.title)

        async def get_member(uid):
            return FakeMember(FakeCMS.OWNER)

        admin_chat.get_member = get_member
        query = types.SimpleNamespace(
            from_user=types.SimpleNamespace(id=1),
            data="decline_joinreq_uest_1303",
            message=types.SimpleNamespace(chat=admin_chat),
            answer=_async_noop,
            edit_message_text=_async_noop,
        )
        asyncio.run(auto_join.accept_decline_request(client, query))
        assert db_mod.BulkPending().has(chat.id, 1303) is False
    finally:
        sys.modules.clear()
        sys.modules.update(saved_modules)
        fake_app.registrations[:] = saved_registrations


async def _async_noop(*args, **kwargs):
    return None
