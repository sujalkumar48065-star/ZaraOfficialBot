"""Core helpers and sequential worker for the hidden Bulk Approval feature.

Telegram API limitation
-----------------------
Telegram does not let a bot enumerate a chat's pending join requests:

* The Bot API has no ``getChatJoinRequests`` method.
* MTProto ``messages.getChatInviteImporters`` is user-only; calling it with a
  bot token returns ``BOT_METHOD_INVALID`` (verified live on this deployment).

Telegram does send every new request to an admin bot as a
``chat_join_request`` update.  The bot therefore records those updates in its
database and treats the tracked rows as the pending queue.  Entries are removed
when a request is approved/declined through the bot, when the user joins, or
when Telegram reports that the request is no longer pending.  No user session
or API restriction bypass is involved.

This module has no Pyrogram/Curse imports so the logic can be unit-tested
without starting the bot.
"""

from __future__ import annotations

from html import escape as html_escape
from time import time
from typing import Any, Awaitable, Callable

GAP_OPTIONS = (5, 10)
DEFAULT_GAP_SECONDS = 5
DEFAULT_DM_ENABLED = False
WELCOME_START_PARAM = "group_welcome"
WELCOME_BUTTON_TEXT = "✦ TAP AND SEE MAGIC ✦"
WELCOME_TEXT_TEMPLATE = (
    "Your request was approved in {group_name}! 🎉\n"
    "Something interesting is waiting for you. ✨"
)

CALLBACK_PREFIX = "bulkapproval"
CALLBACK_GAP = f"{CALLBACK_PREFIX}:gap"
CALLBACK_DM = f"{CALLBACK_PREFIX}:dm"
CALLBACK_DM_LABEL = f"{CALLBACK_PREFIX}:dm_label"
CALLBACK_REFRESH = f"{CALLBACK_PREFIX}:refresh"
CALLBACK_START = f"{CALLBACK_PREFIX}:start"
CALLBACK_CANCEL = f"{CALLBACK_PREFIX}:cancel"

FATAL_CHAT_MESSAGE = (
    "Bot no longer has permission to approve join requests in this group."
)
TEMPORARY_ERROR_MESSAGE = (
    "Temporary Telegram/network interruption. Progress was saved; start "
    "approval again to continue."
)
UNEXPECTED_ERROR_MESSAGE = (
    "Unexpected issue; progress was saved. Start approval again to continue."
)

_FATAL_CHAT_TOKENS = (
    "CHAT_ADMIN_REQUIRED",
    "CHAT_ADMIN_INVITE_REQUIRED",
    "CHANNEL_PRIVATE",
    "PEER_ID_INVALID",
    "CHAT_WRITE_FORBIDDEN",
    "CHAT_FORBIDDEN",
    "CHANNEL_INVALID",
    "CHAT_INVALID",
)
_PERMANENT_USER_TOKENS = (
    "USER_IS_BLOCKED",
    "INPUT_USER_DEACTIVATED",
    "USER_DEACTIVATED",
    "USER_KICKED",
    "USER_BANNED_IN_CHANNEL",
    "USER_DEACTIVATED_BAN",
    "USER_ID_INVALID",
)


def normalize_gap(value: Any) -> int:
    """Return a supported approval gap, falling back to the 5 second default."""

    try:
        gap = int(value)
    except (TypeError, ValueError):
        return DEFAULT_GAP_SECONDS
    return gap if gap in GAP_OPTIONS else DEFAULT_GAP_SECONDS


def normalize_dm_enabled(value: Any) -> bool:
    """Normalise persisted or user-supplied DM toggle values."""

    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "on", "yes", "enabled"}
    return False


def bot_deep_link(username: str) -> str:
    """Build the bot start deep link used by the welcome button."""

    clean = str(username or "").strip().lstrip("@")
    if clean:
        return f"https://t.me/{clean}?start={WELCOME_START_PARAM}"
    return f"https://t.me/?start={WELCOME_START_PARAM}"


def welcome_message(group_name: str) -> str:
    """Exact transactional message sent after a successful approval."""

    return WELCOME_TEXT_TEMPLATE.format(group_name=group_name or "this group")


def _get(source: Any, key: str, default: Any = None) -> Any:
    if isinstance(source, dict):
        return source.get(key, default)
    return getattr(source, key, default)


class JobState:
    """In-memory task state; ``to_record`` is persisted for recovery."""

    def __init__(
        self,
        chat_id: int,
        *,
        total: int = 0,
        gap_seconds: Any = DEFAULT_GAP_SECONDS,
        dm_enabled: Any = DEFAULT_DM_ENABLED,
        started_by: int | None = None,
        **kwargs: Any,
    ) -> None:
        self.chat_id = int(chat_id)
        self.total = int(total or 0)
        self.processed = int(kwargs.get("processed", 0) or 0)
        self.approved = int(kwargs.get("approved", 0) or 0)
        self.skipped = int(kwargs.get("skipped", 0) or 0)
        self.failed = int(kwargs.get("failed", 0) or 0)
        self.gap_seconds = normalize_gap(gap_seconds)
        self.dm_enabled = normalize_dm_enabled(dm_enabled)
        self.dm_sent = int(kwargs.get("dm_sent", 0) or 0)
        self.dm_skipped = int(kwargs.get("dm_skipped", 0) or 0)
        self.status = str(kwargs.get("status") or "running")
        self.note = str(kwargs.get("note") or "")
        self.error = str(kwargs.get("error") or "")
        self.started_by = kwargs.get("started_by", started_by)
        now = time()
        self.started_at = float(kwargs.get("started_at") or now)
        self.updated_at = float(kwargs.get("updated_at") or now)

    def touch(self) -> None:
        self.updated_at = time()

    def to_record(self) -> dict[str, Any]:
        return {
            "chat_id": self.chat_id,
            "total": self.total,
            "processed": self.processed,
            "approved": self.approved,
            "skipped": self.skipped,
            "failed": self.failed,
            "gap_seconds": self.gap_seconds,
            "dm_enabled": self.dm_enabled,
            "dm_sent": self.dm_sent,
            "dm_skipped": self.dm_skipped,
            "status": self.status,
            "note": self.note,
            "error": self.error,
            "started_by": self.started_by,
            "started_at": self.started_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_record(cls, record: dict[str, Any]) -> "JobState":
        return cls(
            int(record.get("chat_id")),
            total=record.get("total", 0),
            gap_seconds=record.get("gap_seconds", DEFAULT_GAP_SECONDS),
            dm_enabled=record.get("dm_enabled", DEFAULT_DM_ENABLED),
            started_by=record.get("started_by"),
            **{
                key: record.get(key)
                for key in (
                    "processed",
                    "approved",
                    "skipped",
                    "failed",
                    "dm_sent",
                    "dm_skipped",
                    "status",
                    "note",
                    "error",
                    "started_at",
                    "updated_at",
                )
                if record.get(key) is not None
            },
        )


class BulkJobRegistry:
    """Prevents two simultaneous approval jobs for the same chat."""

    def __init__(self) -> None:
        self._jobs: dict[int, JobState] = {}

    def get(self, chat_id: int) -> JobState | None:
        return self._jobs.get(int(chat_id))

    def is_running(self, chat_id: int) -> bool:
        job = self.get(chat_id)
        return bool(job is not None and job.status == "running")

    def try_start(self, state: JobState) -> bool:
        chat_id = int(state.chat_id)
        if self.is_running(chat_id):
            return False
        self._jobs[chat_id] = state
        return True

    def finish(self, chat_id: int, state: JobState | None = None) -> bool:
        chat_id = int(chat_id)
        current = self._jobs.get(chat_id)
        if current is None:
            return False
        if state is not None and current is not state:
            return False
        self._jobs.pop(chat_id, None)
        return True


def classify_join_error(exc: BaseException) -> str:
    """Classify Telegram/network errors without importing Pyrogram classes."""

    name = type(exc).__name__
    text = str(exc).upper()

    if name == "FloodWait" or "FLOOD_WAIT" in text:
        return "flood"
    if name == "UserAlreadyParticipant" or "USER_ALREADY_PARTICIPANT" in text:
        return "already_participant"
    if (
        name == "UserNotParticipant"
        or "HIDE_REQUESTER_MISSING" in text
        or "HIDE_REQUESTER" in text
        or "REQUEST_NOT_FOUND" in text
        or "USER_NOT_PARTICIPANT" in text
    ):
        return "no_longer_pending"
    if (
        name
        in {
            "ChatAdminRequired",
            "ChatAdminInviteRequired",
            "ChannelPrivate",
            "PeerIdInvalid",
            "ChatWriteForbidden",
            "ChatForbidden",
            "ChannelInvalid",
        }
        or any(token in text for token in _FATAL_CHAT_TOKENS)
    ):
        return "fatal_chat"
    if (
        name
        in {
            "UserIsBlocked",
            "InputUserDeactivated",
            "UserDeactivated",
            "UserDeactivatedBan",
            "UserKicked",
            "UserBannedInChannel",
        }
        or any(token in text for token in _PERMANENT_USER_TOKENS)
    ):
        return "permanent_user"
    if (
        isinstance(exc, (TimeoutError, ConnectionError, OSError))
        or name
        in {
            "TimeoutError",
            "ConnectionError",
            "OSError",
            "ConnectionResetError",
            "BrokenPipeError",
            "ServiceUnavailable",
            "InternalServerError",
            "UnknownError",
        }
    ):
        return "temporary"
    return "unknown"


def last_run_summary(record: Any) -> str:
    """Short, user-safe summary of the last persisted job for this chat."""

    if not record:
        return ""
    status = str(_get(record, "status", "") or "")
    approved = int(_get(record, "approved", 0) or 0)
    skipped = int(_get(record, "skipped", 0) or 0)
    failed = int(_get(record, "failed", 0) or 0)
    processed = int(_get(record, "processed", 0) or 0)
    total = int(_get(record, "total", 0) or 0)
    dm_sent = int(_get(record, "dm_sent", 0) or 0)

    if status == "completed":
        return (
            f"Last run: Completed · Approved: {approved} · Skipped: {skipped} "
            f"· Failed: {failed} · DM sent: {dm_sent}"
        )
    if status == "cancelled":
        return (
            f"Last run: Cancelled · Processed: {processed}/{total} "
            f"· Approved: {approved}"
        )
    if status == "interrupted":
        return (
            f"Last run: Interrupted by restart · Processed: {processed}/{total} "
            f"· Approved: {approved}"
        )
    if status == "error":
        error = str(
            _get(record, "error", "") or "Stopped before completion; progress saved."
        )
        return (
            f"Last run: Stopped · {error} · Approved: {approved} "
            f"· Skipped: {skipped} · Failed: {failed}"
        )
    if status == "running":
        return f"Last run: Running · Processed: {processed}/{total}"
    return ""


def panel_text(group_name: str, pending_count: int, last_record: Any = None) -> str:
    group = html_escape(str(group_name or "this group"), quote=False)
    lines = [
        "<b>BULK APPROVAL</b>",
        f"Group: <b>{group}</b>",
        f"Total Pending Requests: <b>{int(pending_count or 0)}</b>",
    ]
    summary = last_run_summary(last_record)
    if summary:
        lines.append(f"<i>{html_escape(summary, quote=False)}</i>")
    lines.extend(["", "<b>Approval Gap</b>"])
    return "\n".join(lines)


def _gap_label(seconds: int, selected: bool) -> str:
    return f"✅ {seconds} Seconds" if selected else f"{seconds} Seconds"


def panel_rows(gap_seconds: Any, dm_enabled: Any) -> list[list[dict[str, str]]]:
    gap = normalize_gap(gap_seconds)
    dm = normalize_dm_enabled(dm_enabled)
    return [
        [
            {
                "text": _gap_label(5, gap == 5),
                "callback_data": f"{CALLBACK_GAP}:5",
            },
            {
                "text": _gap_label(10, gap == 10),
                "callback_data": f"{CALLBACK_GAP}:10",
            },
        ],
        [
            {"text": "DM MESSAGE", "callback_data": CALLBACK_DM_LABEL},
            {
                "text": "✅ ON" if dm else "❌ OFF",
                "callback_data": CALLBACK_DM,
            },
        ],
        [{"text": "🔄 Refresh", "callback_data": CALLBACK_REFRESH}],
        [{"text": "START APPROVAL", "callback_data": CALLBACK_START}],
    ]


def running_panel_text(group_name: str, state: Any) -> str:
    group = html_escape(str(group_name or "this group"), quote=False)
    total = int(_get(state, "total", 0) or 0)
    processed = int(_get(state, "processed", 0) or 0)
    approved = int(_get(state, "approved", 0) or 0)
    skipped = int(_get(state, "skipped", 0) or 0)
    failed = int(_get(state, "failed", 0) or 0)
    dm_sent = int(_get(state, "dm_sent", 0) or 0)
    dm_skipped = int(_get(state, "dm_skipped", 0) or 0)
    note = str(_get(state, "note", "") or "Processing requests...")
    dm_enabled = normalize_dm_enabled(_get(state, "dm_enabled", False))
    lines = [
        "<b>BULK APPROVAL — RUNNING</b>",
        f"Group: <b>{group}</b>",
        f"Total Pending Requests: <b>{total}</b>",
        f"Progress: <b>{processed}/{total}</b>",
        f"Approved: <b>{approved}</b> · Skipped: <b>{skipped}</b> · Failed: <b>{failed}</b>",
    ]
    if dm_enabled:
        lines.append(
            f"DM sent: <b>{dm_sent}</b> · DM skipped: <b>{dm_skipped}</b>"
        )
    lines.append(f"Status: {html_escape(note, quote=False)}")
    return "\n".join(lines)


def running_panel_rows() -> list[list[dict[str, str]]]:
    return [[{"text": "CANCEL", "callback_data": CALLBACK_CANCEL}]]


async def _notify(state: JobState, on_progress: Callable[[JobState], Awaitable[None]] | None) -> None:
    state.touch()
    if on_progress is not None:
        await on_progress(state)


def _safe_remove(remove_pending: Callable[[int], Any], user_id: int) -> None:
    try:
        remove_pending(user_id)
    except Exception:
        # The plugin wrapper logs database failures; never crash the job here.
        pass


async def _wait_gap(
    state: JobState,
    wait: Callable[[float], Awaitable[bool]],
    seconds: float,
) -> bool:
    """Wait for ``seconds``; return False when cancellation interrupted it."""

    if seconds <= 0:
        return True
    if not await wait(float(seconds)):
        state.status = "cancelled"
        state.note = "Cancelled"
        return False
    return True


async def process_pending_requests(
    state: JobState,
    pending: list[dict[str, Any]],
    *,
    is_cancelled: Callable[[], bool],
    wait: Callable[[float], Awaitable[bool]],
    is_pending: Callable[[int], bool],
    is_member: Callable[[int], Awaitable[bool]],
    approve: Callable[[int], Awaitable[Any]],
    remove_pending: Callable[[int], Any],
    send_welcome: Callable[[int], Awaitable[bool]] | None = None,
    on_progress: Callable[[JobState], Awaitable[None]] | None = None,
) -> JobState:
    """Process the tracked queue sequentially, respecting Telegram limits.

    ``wait(seconds)`` must return True after a full wait, or False when
    cancellation interrupted the wait.  ``approve`` should perform only the
    Telegram approval; welcome DM eligibility/sending happens afterwards.
    """

    state.total = len(pending)
    state.status = "running"
    state.note = ""
    state.error = ""
    await _notify(state, on_progress)

    last_index = len(pending) - 1
    for index, item in enumerate(pending):
        if is_cancelled():
            state.status = "cancelled"
            state.note = "Cancelled"
            break

        try:
            user_id = int(
                item.get("user_id") if isinstance(item, dict) else item["user_id"]
            )
        except Exception:
            state.failed += 1
            state.processed += 1
            await _notify(state, on_progress)
            continue

        handled = False
        if not is_pending(user_id):
            state.skipped += 1
            handled = True
        else:
            try:
                already_member = bool(await is_member(user_id))
            except Exception:
                already_member = False
            if already_member:
                _safe_remove(remove_pending, user_id)
                state.skipped += 1
                handled = True

        if handled:
            state.processed += 1
            state.note = ""
            await _notify(state, on_progress)
            continue

        request_done = False
        approved_ok = False
        retries = 0
        flood_retries = 0
        abort = False

        while True:
            if is_cancelled():
                state.status = "cancelled"
                state.note = "Cancelled"
                abort = True
                break

            try:
                await approve(user_id)
                request_done = True
                approved_ok = True
                _safe_remove(remove_pending, user_id)
                state.approved += 1
                break
            except Exception as exc:
                kind = classify_join_error(exc)
                if kind == "flood":
                    flood_retries += 1
                    if flood_retries > 10:
                        state.status = "error"
                        state.error = TEMPORARY_ERROR_MESSAGE
                        state.note = state.error
                        abort = True
                        break
                    delay = (
                        max(
                            1,
                            int(
                                getattr(exc, "value", state.gap_seconds)
                                or state.gap_seconds
                            ),
                        )
                        + 1
                    )
                    state.note = f"Rate limited by Telegram. Waiting {delay}s..."
                    await _notify(state, on_progress)
                    if not await wait(float(delay)):
                        state.status = "cancelled"
                        state.note = "Cancelled"
                        abort = True
                        break
                    continue

                if kind in {"already_participant", "no_longer_pending"}:
                    _safe_remove(remove_pending, user_id)
                    state.skipped += 1
                    request_done = True
                    break

                if kind == "fatal_chat":
                    state.status = "error"
                    state.error = FATAL_CHAT_MESSAGE
                    state.note = FATAL_CHAT_MESSAGE
                    abort = True
                    break

                if kind == "permanent_user":
                    _safe_remove(remove_pending, user_id)
                    state.failed += 1
                    request_done = True
                    break

                # Temporary/network failures and unknown RPC errors: retry a
                # small, bounded number of times, then stop without losing the
                # remaining tracked requests.
                retries += 1
                if retries <= 2:
                    delay = 2**retries
                    state.note = (
                        "Temporary Telegram/network issue. "
                        f"Retrying in {delay}s..."
                    )
                    await _notify(state, on_progress)
                    if not await wait(float(delay)):
                        state.status = "cancelled"
                        state.note = "Cancelled"
                        abort = True
                        break
                    continue

                state.status = "error"
                state.error = TEMPORARY_ERROR_MESSAGE
                state.note = state.error
                abort = True
                break

        if abort:
            break

        if request_done:
            if approved_ok and state.dm_enabled and send_welcome is not None:
                try:
                    sent = bool(await send_welcome(user_id))
                except Exception:
                    sent = False
                if sent:
                    state.dm_sent += 1
                else:
                    state.dm_skipped += 1

            state.processed += 1
            state.note = ""
            await _notify(state, on_progress)

            # The selected gap is applied between actual approvals only.
            if approved_ok and index < last_index and not await _wait_gap(
                state, wait, state.gap_seconds
            ):
                break

    if state.status == "running":
        state.status = "completed"
        state.note = ""
    elif state.status == "cancelled":
        state.note = "Cancelled"
    elif state.status == "error":
        state.note = state.error or TEMPORARY_ERROR_MESSAGE

    await _notify(state, on_progress)
    return state
