"""Hidden Bulk Approval feature.

Command ``/bulkrequest`` is intentionally not listed in help menus, start
buttons, README feature sections, or the BotFather command list (which is set
explicitly in ``bot_class.py``).

Telegram API note
-----------------
A bot cannot enumerate a chat's pending join requests: the Bot API has no
listing method, and MTProto ``messages.getChatInviteImporters`` returns
``BOT_METHOD_INVALID`` for bot tokens.  Pending requests are therefore tracked
from real ``chat_join_request`` updates in ``BulkPending`` and reconciled when
requests are approved/declined or users join.  No user session or API bypass
is used.

``ChatJoinRequest.user_chat_id`` is not exposed by Pyrogram 2.1.23, so there is
no pre-approval DM channel.  When the DM toggle is ON, the bot approves first
and only then attempts the transactional welcome message; Telegram rejects
that message for users who never started the bot, and the failure is treated
as skipped and never retried as a confirmation.
"""

import asyncio

from pyrogram import StopPropagation, filters
from pyrogram.enums import ChatMemberStatus as CMS
from pyrogram.enums import ChatType
from pyrogram.errors import FloodWait, MessageNotModified, RPCError, UserNotParticipant
from pyrogram.types import (
    CallbackQuery,
    ChatJoinRequest,
    ChatMemberUpdated,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from Curse import LOGGER
from Curse.bot_class import app
from Curse.database.bulkapproval_db import BulkJobs, BulkPending, BulkSettings
from Curse.utils.bulk_approval import (
    CALLBACK_PREFIX,
    GAP_OPTIONS,
    UNEXPECTED_ERROR_MESSAGE,
    WELCOME_BUTTON_TEXT,
    BulkJobRegistry,
    JobState,
    bot_deep_link,
    normalize_gap,
    panel_rows,
    panel_text,
    process_pending_requests,
    running_panel_rows,
    running_panel_text,
    welcome_message,
)
from Curse.utils.custom_filters import command
from Curse.vars import Config

REGISTRY = BulkJobRegistry()
_JOB_RUNTIME: dict[int, dict] = {}


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------


def _is_group(chat) -> bool:
    return getattr(chat, "type", None) in (ChatType.GROUP, ChatType.SUPERGROUP)


def _markup(rows):
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(**spec) for spec in row] for row in rows]
    )


async def _answer(q: CallbackQuery, text: str | None = None, show_alert: bool = False):
    try:
        if text:
            await q.answer(text, show_alert=show_alert)
        else:
            await q.answer()
    except Exception:
        pass


async def _edit_panel(c, chat_id: int, message_id: int, text: str, rows) -> None:
    try:
        await c.edit_message_text(
            chat_id,
            message_id,
            text,
            parse_mode="HTML",
            disable_web_page_preview=True,
            reply_markup=_markup(rows),
        )
    except MessageNotModified:
        pass
    except RPCError as exc:
        LOGGER.warning("Bulk approval panel edit failed: %s", type(exc).__name__)
    except Exception:
        LOGGER.error("Bulk approval panel edit crashed", exc_info=True)


async def _bot_username(c) -> str:
    username = (
        getattr(getattr(c, "me", None), "username", None)
        or getattr(Config, "BOT_USERNAME", "")
        or ""
    )
    username = str(username).strip().lstrip("@")
    if not username:
        try:
            me = await c.get_me()
            username = str(getattr(me, "username", "") or "").strip().lstrip("@")
        except Exception:
            LOGGER.error("Could not resolve bot username for bulk approval", exc_info=True)
    return username


async def _is_admin(c, chat_id: int, user_id: int) -> bool:
    try:
        member = await c.get_chat_member(chat_id, user_id)
    except Exception:
        return False
    return getattr(member, "status", None) in (CMS.OWNER, CMS.ADMINISTRATOR)


async def _bot_can_approve(c, chat_id: int) -> tuple[bool, str]:
    bot_id = getattr(getattr(c, "me", None), "id", None)
    if bot_id is None:
        try:
            bot_id = (await c.get_me()).id
        except Exception:
            LOGGER.error("Bulk approval could not resolve bot id", exc_info=True)
            return (
                False,
                "I couldn't verify my administrator rights in this group. Please try again later.",
            )
    try:
        member = await c.get_chat_member(chat_id, bot_id)
    except Exception as exc:
        LOGGER.warning("Bulk approval permission check failed: %s", type(exc).__name__)
        return (
            False,
            "I couldn't verify my administrator rights in this group. Please try again later.",
        )
    status = getattr(member, "status", None)
    if status not in (CMS.ADMINISTRATOR, CMS.OWNER):
        return (
            False,
            "I need to be an administrator in this group with the Invite Users permission to approve join requests.",
        )
    if status == CMS.ADMINISTRATOR:
        privileges = getattr(member, "privileges", None)
        if not privileges or not bool(getattr(privileges, "can_invite_users", False)):
            return (
                False,
                "I need the Invite Users administrator permission to approve join requests.",
            )
    return True, ""


def _recover_stale_job(chat_id: int):
    try:
        if REGISTRY.get(chat_id) is not None:
            return BulkJobs().get(chat_id)
        record = BulkJobs().get(chat_id)
        if record and record.get("status") == "running":
            record = BulkJobs().mark_interrupted(chat_id)
            LOGGER.info("Recovered stale bulk approval job chat=%s", chat_id)
        return record
    except Exception:
        LOGGER.error("Bulk approval job recovery failed", exc_info=True)
        return None


def _idle_panel_data(chat_id: int, group_name: str):
    settings = BulkSettings().get(chat_id)
    count = BulkPending().count_pending(chat_id)
    last = _recover_stale_job(chat_id)
    return (
        panel_text(group_name, count, last_record=last),
        panel_rows(settings["gap_seconds"], settings["dm_enabled"]),
    )


def _running_panel_data(chat_id: int, group_name: str, state: JobState):
    return running_panel_text(group_name, state), running_panel_rows()


def _remove_pending(chat_id: int, user_id: int) -> None:
    try:
        BulkPending().remove(chat_id, user_id)
    except Exception:
        LOGGER.error(
            "Failed to clear tracked join request chat=%s user=%s",
            chat_id,
            user_id,
            exc_info=True,
        )


def _pending_has(chat_id: int, user_id: int) -> bool:
    try:
        return BulkPending().has(chat_id, user_id)
    except Exception:
        LOGGER.error("Bulk approval pending lookup failed", exc_info=True)
        return True


def _release_job(chat_id: int, state: JobState) -> None:
    runtime = _JOB_RUNTIME.get(chat_id)
    if runtime and runtime.get("state") is state:
        _JOB_RUNTIME.pop(chat_id, None)
    REGISTRY.finish(chat_id, state)


# ---------------------------------------------------------------------------
# handlers
# ---------------------------------------------------------------------------


@app.on_chat_join_request(filters.all, group=-10)
async def track_join_request(c: app, j: ChatJoinRequest):
    """Record every real join-request update before existing handlers run."""

    try:
        user = getattr(j, "from_user", None)
        chat = getattr(j, "chat", None)
        if not user or not chat:
            return
        date = getattr(j, "date", None)
        requested_at = None
        if date is not None and hasattr(date, "timestamp"):
            requested_at = date.timestamp()
        BulkPending().add(chat.id, user.id, requested_at=requested_at)
    except Exception:
        LOGGER.error("Bulk approval join-request tracking failed", exc_info=True)


@app.on_chat_member_updated(filters.group, group=-10)
async def sync_member_joined(c: app, member: ChatMemberUpdated):
    """Remove tracked pending rows when a user actually joins the group."""

    try:
        new_member = getattr(member, "new_chat_member", None)
        chat = getattr(member, "chat", None)
        user = getattr(new_member, "user", None)
        if not new_member or not chat or not user:
            return
        status = getattr(new_member, "status", None)
        joined = status in (CMS.MEMBER, CMS.ADMINISTRATOR, CMS.OWNER) or (
            status == CMS.RESTRICTED
            and bool(getattr(new_member, "is_member", False))
        )
        if joined:
            BulkPending().remove(chat.id, user.id)
    except Exception:
        LOGGER.error("Bulk approval member-join sync failed", exc_info=True)


async def _handle_bulkrequest_command(c, m: Message) -> None:
    if not m.chat or not _is_group(m.chat):
        await m.reply_text(
            "Use /bulkrequest inside the group where you want to approve join requests."
        )
        return
    if not m.from_user or not await _is_admin(c, m.chat.id, m.from_user.id):
        await m.reply_text("Only group admins can use this command.")
        return
    ok, reason = await _bot_can_approve(c, m.chat.id)
    if not ok:
        await m.reply_text(reason)
        return

    group_name = getattr(m.chat, "title", None) or "this group"
    active = REGISTRY.get(m.chat.id)
    if active is not None and active.status == "running":
        text, rows = _running_panel_data(m.chat.id, group_name, active)
    else:
        text, rows = _idle_panel_data(m.chat.id, group_name)
    await m.reply_text(
        text,
        reply_markup=_markup(rows),
        parse_mode="HTML",
        disable_web_page_preview=True,
    )


@app.on_message(command(["bulkrequest"]), group=-10)
async def bulkrequest_command(c: app, m: Message):
    # Hidden command: handled in a dedicated early group and stopped from
    # leaking into unrelated catch-all handlers/chatbots.
    try:
        await _handle_bulkrequest_command(c, m)
    except Exception:
        LOGGER.error("Bulk approval command failed", exc_info=True)
        try:
            await m.reply_text(
                "Couldn't open the Bulk Approval panel right now. Please try again later."
            )
        except Exception:
            pass
    raise StopPropagation


async def _start_approval(
    c, q: CallbackQuery, chat_id: int, message_id: int, group_name: str
) -> None:
    active = REGISTRY.get(chat_id)
    if active is not None and active.status == "running":
        await _answer(
            q, "An approval task is already running in this group.", show_alert=True
        )
        return

    ok, reason = await _bot_can_approve(c, chat_id)
    if not ok:
        await _answer(q, reason, show_alert=True)
        text, rows = _idle_panel_data(chat_id, group_name)
        await _edit_panel(c, chat_id, message_id, text, rows)
        return

    pending = BulkPending().list_pending(chat_id)
    if not pending:
        await _answer(q, "No pending join requests to approve.", show_alert=True)
        text, rows = _idle_panel_data(chat_id, group_name)
        await _edit_panel(c, chat_id, message_id, text, rows)
        return

    settings = BulkSettings().get(chat_id)
    state = JobState(
        chat_id=chat_id,
        total=len(pending),
        gap_seconds=settings["gap_seconds"],
        dm_enabled=settings["dm_enabled"],
        started_by=getattr(getattr(q, "from_user", None), "id", None),
    )
    if not REGISTRY.try_start(state):
        await _answer(
            q, "An approval task is already running in this group.", show_alert=True
        )
        return

    cancel_event = asyncio.Event()
    runtime = {"state": state, "cancel": cancel_event, "task": None}
    _JOB_RUNTIME[chat_id] = runtime
    try:
        BulkJobs().save(state.to_record())
    except Exception:
        LOGGER.error("Failed to persist bulk approval job start", exc_info=True)

    await _answer(q, "Approval started.")
    text, rows = _running_panel_data(chat_id, group_name, state)
    await _edit_panel(c, chat_id, message_id, text, rows)

    try:
        runtime["task"] = asyncio.create_task(
            _run_job(
                c,
                state,
                pending,
                cancel_event,
                group_name,
                chat_id,
                message_id,
            )
        )
    except Exception:
        LOGGER.error("Failed to create bulk approval task", exc_info=True)
        state.status = "error"
        state.error = UNEXPECTED_ERROR_MESSAGE
        state.note = state.error
        _release_job(chat_id, state)
        try:
            BulkJobs().save(state.to_record())
        except Exception:
            pass
        text, rows = _idle_panel_data(chat_id, group_name)
        await _edit_panel(c, chat_id, message_id, text, rows)


async def _run_job(
    c,
    state: JobState,
    pending: list[dict],
    cancel_event: asyncio.Event,
    group_name: str,
    chat_id: int,
    message_id: int,
) -> None:
    async def wait(seconds: float) -> bool:
        if cancel_event.is_set():
            return False
        if seconds <= 0:
            return True
        try:
            await asyncio.wait_for(cancel_event.wait(), timeout=float(seconds))
            return False
        except asyncio.TimeoutError:
            return not cancel_event.is_set()

    async def is_member(user_id: int) -> bool:
        try:
            member = await c.get_chat_member(chat_id, user_id)
        except UserNotParticipant:
            return False
        except RPCError:
            return False
        status = getattr(member, "status", None)
        if status in (CMS.OWNER, CMS.ADMINISTRATOR, CMS.MEMBER):
            return True
        if status == CMS.RESTRICTED and bool(
            getattr(member, "is_member", False)
        ):
            return True
        return False

    async def send_welcome(user_id: int) -> bool:
        # Approve-first rule: this is only called after Telegram accepted the
        # approval.  Pyrogram 2.1.23 has no user_chat_id, so no pre-approval
        # message is possible; a DM failure is normal for non-started users.
        username = await _bot_username(c)
        if not username:
            return False
        message_text = welcome_message(group_name)
        markup = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        WELCOME_BUTTON_TEXT, url=bot_deep_link(username)
                    )
                ]
            ]
        )
        try:
            await c.send_message(user_id, message_text, reply_markup=markup)
            return True
        except FloodWait as exc:
            delay = max(1, int(getattr(exc, "value", 1) or 1)) + 1
            LOGGER.warning("Bulk approval welcome DM FloodWait %ss", delay)
            if not await wait(delay):
                return False
            try:
                await c.send_message(user_id, message_text, reply_markup=markup)
                return True
            except RPCError as retry_exc:
                LOGGER.info(
                    "Bulk approval welcome DM skipped user=%s reason=%s",
                    user_id,
                    type(retry_exc).__name__,
                )
                return False
            except Exception:
                LOGGER.error(
                    "Bulk approval welcome DM retry failed user=%s",
                    user_id,
                    exc_info=True,
                )
                return False
        except RPCError as exc:
            LOGGER.info(
                "Bulk approval welcome DM skipped user=%s reason=%s",
                user_id,
                type(exc).__name__,
            )
            return False
        except Exception:
            LOGGER.error(
                "Bulk approval welcome DM failed user=%s", user_id, exc_info=True
            )
            return False

    async def on_progress(progress_state: JobState) -> None:
        try:
            BulkJobs().save(progress_state.to_record())
        except Exception:
            LOGGER.error("Failed to persist bulk approval progress", exc_info=True)
        if progress_state.status == "running":
            text, rows = _running_panel_data(chat_id, group_name, progress_state)
            await _edit_panel(c, chat_id, message_id, text, rows)
            return
        _release_job(chat_id, state)
        try:
            text, rows = _idle_panel_data(chat_id, group_name)
            await _edit_panel(c, chat_id, message_id, text, rows)
        except Exception:
            LOGGER.error("Failed to render final bulk approval panel", exc_info=True)

    try:
        await process_pending_requests(
            state,
            pending,
            is_cancelled=cancel_event.is_set,
            wait=wait,
            is_pending=lambda uid: _pending_has(chat_id, uid),
            is_member=is_member,
            approve=lambda uid: c.approve_chat_join_request(chat_id, uid),
            remove_pending=lambda uid: _remove_pending(chat_id, uid),
            send_welcome=send_welcome if state.dm_enabled else None,
            on_progress=on_progress,
        )
    except Exception:
        LOGGER.error("Bulk approval job crashed chat=%s", chat_id, exc_info=True)
        state.status = "error"
        state.error = UNEXPECTED_ERROR_MESSAGE
        state.note = state.error
        try:
            BulkJobs().save(state.to_record())
        except Exception:
            LOGGER.error("Failed to persist failed bulk approval job", exc_info=True)
        _release_job(chat_id, state)
        try:
            text, rows = _idle_panel_data(chat_id, group_name)
            await _edit_panel(c, chat_id, message_id, text, rows)
        except Exception:
            LOGGER.error("Failed to render failed bulk approval panel", exc_info=True)
    finally:
        _release_job(chat_id, state)


async def _handle_bulkapproval_callback(c, q: CallbackQuery) -> None:
    if not q.message or not getattr(q.message, "chat", None):
        await _answer(q, "This panel is no longer available.", show_alert=True)
        return
    chat = q.message.chat
    chat_id = chat.id
    message_id = q.message.id
    if not _is_group(chat):
        await _answer(q, "This panel only works in groups.", show_alert=True)
        return
    if not q.from_user or not await _is_admin(c, chat_id, q.from_user.id):
        await _answer(q, "Only group admins can use this panel.", show_alert=True)
        return

    group_name = getattr(chat, "title", None) or "this group"
    parts = (q.data or "").split(":")
    action = parts[1] if len(parts) > 1 else ""

    if action == "dm_label":
        await _answer(q)
        return

    if action not in {"gap", "dm", "refresh", "start", "cancel"}:
        await _answer(q, "Unknown option.", show_alert=True)
        return

    active = REGISTRY.get(chat_id)
    if active is not None and active.status == "running":
        if action == "cancel":
            runtime = _JOB_RUNTIME.get(chat_id)
            event = runtime.get("cancel") if runtime else None
            if event is not None:
                event.set()
            active.note = "Cancellation requested..."
            await _answer(q, "Cancellation requested.")
            text, rows = _running_panel_data(chat_id, group_name, active)
            await _edit_panel(c, chat_id, message_id, text, rows)
            return
        if action == "refresh":
            await _answer(q, "Refreshing...")
            text, rows = _running_panel_data(chat_id, group_name, active)
            await _edit_panel(c, chat_id, message_id, text, rows)
            return
        if action == "start":
            await _answer(
                q,
                "An approval task is already running in this group.",
                show_alert=True,
            )
            return
        await _answer(
            q, "Settings cannot be changed while approval is running.", show_alert=True
        )
        return

    if action == "cancel":
        await _answer(q, "No approval task is running.", show_alert=True)
        text, rows = _idle_panel_data(chat_id, group_name)
        await _edit_panel(c, chat_id, message_id, text, rows)
        return

    if action == "gap":
        if len(parts) < 3 or parts[2] not in {str(option) for option in GAP_OPTIONS}:
            await _answer(q, "Invalid approval gap.", show_alert=True)
            return
        gap = normalize_gap(parts[2])
        BulkSettings().set_gap(chat_id, gap)
        await _answer(q, f"Approval gap set to {gap} seconds.")
        text, rows = _idle_panel_data(chat_id, group_name)
        await _edit_panel(c, chat_id, message_id, text, rows)
        return

    if action == "dm":
        settings = BulkSettings().get(chat_id)
        enabled = not bool(settings.get("dm_enabled", False))
        BulkSettings().set_dm(chat_id, enabled)
        await _answer(q, f"DM message {'ON' if enabled else 'OFF'}.")
        text, rows = _idle_panel_data(chat_id, group_name)
        await _edit_panel(c, chat_id, message_id, text, rows)
        return

    if action == "refresh":
        await _answer(q, "Refreshed.")
        text, rows = _idle_panel_data(chat_id, group_name)
        await _edit_panel(c, chat_id, message_id, text, rows)
        return

    if action == "start":
        await _start_approval(c, q, chat_id, message_id, group_name)
        return


@app.on_callback_query(filters.regex(rf"^{CALLBACK_PREFIX}:"), group=-10)
async def bulkapproval_callback(c: app, q: CallbackQuery):
    try:
        await _handle_bulkapproval_callback(c, q)
    except Exception:
        LOGGER.error("Bulk approval callback failed", exc_info=True)
        try:
            await _answer(
                q, "Something went wrong. Please try again later.", show_alert=True
            )
        except Exception:
            pass
    raise StopPropagation
