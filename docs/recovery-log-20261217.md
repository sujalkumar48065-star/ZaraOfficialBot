# Recovery modification log — 2026-12-17

Backup branch: `recovery-pre-audit-20261217` (pushed to zara remote, points at fc7ff8f).
Base commit repaired: `fc7ff8f` (zara-pyrogram). No command renamed/removed.

## 1. NSFW scanner endpoint migration + error surfacing
- File/function: `Curse/plugins/antinsfw.py` `_scan_bytes`, `nsfw_scan_command`
- Reason: `api-inference.huggingface.co` no longer resolves in DNS (verified:
  ConnectError "No address associated with hostname"); official replacement
  `router.huggingface.co/hf-inference/...` resolves and returns 401 without a
  token (endpoint alive, auth required). Same request/response shape.
- Previous: old HF domain (dead), and `nsfw_scan_command` replied with the raw
  exception text (`Scan failed: {exc}`).
- New: router endpoint; failures logged internally (`LOGGER.warning(...,
  exc_info=True)`) and user gets a friendly unavailable message.
- Test: simulated unconfigured/scan/HF/Sightengine/generic/failure paths —
  verdicts correct, router URL captured, no raw leak in reply.

## 2. Moderation exception classification (bans)
- File/functions: `Curse/plugins/bans.py` — all 10 action handlers
  (tban/stban/dtban/kick/skick/dkick/unban/sban/dban/ban) + `unbanbutton`.
- Reason: `UserAdminInvalid` message was vague ("maybe I wasn't the one who
  changed their permissions"); generic `RPCError` branch showed the raw
  exception to users (`<code>{ef}</code>`); no `FloodWait` handling.
- New: admin/owner → "I cannot perform this action on an administrator or the
  group owner."; FloodWait → wait message with seconds; generic RPCError →
  friendly text to user, full traceback via `LOGGER.error(..., exc_info=True)`.
- Test: simulated unbanbutton (admin-alert, generic-friendly, success paths).

## 3. Moderation exception classification (muting)
- File/functions: `Curse/plugins/muting.py` — 7 action handlers + `unmutebutton`.
- Reason: no `UserAdminInvalid`/`PeerIdInvalid`/`FloodWait` handlers at all —
  muting an admin fell into generic RPCError and showed the raw client
  exception; `RightForbidden` text wrongly said "ban" in mute handlers.
- New: same classification as bans (neutral wording valid for mute/unmute),
  RightForbidden text corrected to action-neutral wording.
- Test: simulated `mute_usr` success (animation caption preserved),
  admin-target, FloodWait, generic RPCError — all friendly, no raw leak;
  simulated `unmutebutton` admin path.

## Verification (this batch)
- `compileall` clean; pytest 44 passed; audit script: 315 commands,
  0 duplicates, 0 syntax errors (unchanged counts).
- pyflakes on touched files: no new issues (one pre-existing unused local).
- grep: no `Some error occured` / `Error: {` raw-leak strings remain in
  bans/muting/antinsfw.

## Not changed / still blocked
- No API keys added: NSFW providers remain unconfigured on Render
  (NSFW_API_*, Sightengine, HF_TOKEN all absent) — module fails open with a
  clear message instead of pretending to scan.
- `/music` YouTube datacenter block, dead lexica upscale (530), Jikan
  unreachable from sandbox — documented, not patched over.

---

# Root-fix round 2 (uncommitted on top of `7aa0bfb` — committed separately below)

## 4. User-facing error hygiene (no raw exceptions)
- Scope: 29 Python files (all user-facing reply/edit/answer/send paths).
- Reason: handlers interpolated raw exception strings into messages
  (`Error: {e}`, `<code>{ef}</code>`, `str(e)`, `{all_e.__class__.__name__} : {all_e}`),
  leaking internal API/network details to users. Also found hidden leaks in
  `approve.py`, `locks.py`, `stickers.py` (two paths), `info.py` (two paths),
  `webss.py`, plus `github.py` raw `print(str(e))`.
- New: every user-facing error now sends a friendly generic message and logs
  internally with `LOGGER.error(..., exc_info=True)`. No raw exception objects
  are included in reply/edit/answer arguments.
- Verified by full AST scan over `Curse/`: remaining exception references are
  internal only (`__init__.py` LOGGER, `quotley.py` `last_error`, and
  `watchers.py` MESSAGE_DUMP internal log channel by design).
- `extras/status.py`: `user_has_permission()` now takes the handler `client`
  instance (previously called the global `app` Client class unbound) and logs
  failures instead of `print(e)`.

## 5. Moderation / permission error classification completion
- `admins.py`: added `FloodWait` handling to fullpromote/promote/demote/
  invitelink and to setgtitle/setgdes/set_user_title/setgpic; admin targets now
  return "I cannot perform this action on an administrator or the group owner."
  instead of the vague message; fixed flood branches in the four setters to
  `return` (previously fell through to a false success reply — caught by sim).
- `flood.py`: added `UserAdminInvalid` + `FloodWait` classification to the two
  unban/unmute callbacks and the four flood-enforcement paths; generic RPCError
  now gives friendly text and logs internally.
- `bans.py` (`kickme`): added FloodWait classification and friendly RPCError.
- `sudo.py` (`chats`): `sleep(60)` was called without `await` on FloodWait;
  now awaits `fw.value + 1` and logs the wait internally.
- `extract_user.py`: fixed undefined `user_found` in the numeric-ID fallback
  lookup path (would raise NameError on double lookup failure).

## 6. `/botadmins` root fixes
- `Curse/plugins/botadmins.py`:
  - handler used global Client class `app` via `await _get_user(app, ...)`
    (unbound method TypeError) → now uses handler `client`.
  - four `mention_html(...)` calls were missing `await` (leaked coroutine repr
    into the staff list) → now awaited.
- Simulation: `get_users` called with `[1, 2, 3, 4]`, all names rendered, no
  coroutine text in output.

## 7. Anime callbacks + external API hardening
- `Curse/plugins/anime.py`:
  - added missing `await cq.answer()` to 6 callbacks (list_update_anilist,
    browse, ns_, watch_, wls, filler) — stopped stuck callback spinners.
  - `get_scheduled` (Jikan): bounded `requests.get(..., timeout=20)` with
    try/except; failure returns friendly "Could not fetch the anime schedule"
    and logs warning, no raw error.
  - `search_filler` / `parse_filler`: timeout=20, safe `None` return on
    failure, `fillers_cmd` + `filler_btn` handle failures with friendly text
    and expired-filler list message.
  - `return_json_senpai` (AniList): `requests.post(..., timeout=20)` via
    `asyncio.to_thread`, HTTP status checked; blocking Jikan/filler calls moved
    to `asyncio.to_thread` so one slow external request doesn't freeze the bot.
- Simulation: network-down Jikan/filler paths return friendly messages with no
  raw text; `ns_` and `filler_btn` call `answer()` and handle expired lists.

## 8. Mass-action and cancellation root fixes
- `Curse/plugins/mass_action.py`:
  - rewrote unbanall/muteall/unmuteall loops to handle every member correctly
    (previous `x` index retried wrong user after failures) and use
    `SPAM_CHATS` cancellation checks.
  - per-user `FloodWait` → sleep and retry; `UserAdminInvalid`/`PeerIdInvalid`
    → log and skip; other `RPCError`/unexpected → log with `exc_info=True` and
    continue (no more `except Exception: pass`).
  - `muteall` protects support staff + current chat admins via local set
    instead of permanently mutating global `SUPPORT_STAFF`.
  - `/kickthefools`: fixed missing `await asyncio.sleep(e.value)` and loop
    indexing; added admin/owner/peer skip + flood retry + logging.
  - `SPAM_CHATS` cleanup in `finally` so cancellation/errors don't leave stale
    state.
- `Curse/plugins/tagall.py`: `/cancel` now also clears `SPAM_CHATS` so it
  actually stops unbanall/muteall/unmuteall (help text promised this).
- Simulations: unbanall/muteall/unmuteall/kickthefools success+FloodWait+
  admin-skip paths pass; SPAM_CHATS clears; `/cancel` for tagall/mass/both/idle
  replies correctly.

## 9. Network / command reliability hardening
- `song.py` (`/music`): yt-dlp options now set `noprogress`, `socket_timeout=25`,
  retries/fragment_retries=3, optional `YT_COOKIES_FILE` support; command now
  respects `PREFIX_HANDLER` (`/` and `!`). Download is already offloaded via
  `asyncio.to_thread` with 300s timeout and temp cleanup.
  Re-tested from sandbox: yt-dlp 2026.10.26 downloaded "Kesariya" successfully
  (2.66 MiB m4a, 172s) with default client; Render runtime still to be verified.
- `upscale.py`: confirmed `_local_upscale` Lanczos fallback works even though
  legacy `lexica.qewertyy.dev` returns HTTP 530; optional remote API path
  remains. Simulation produced resized document + cleaned temp file.
- `github.py`: 15s timeout, HTTP status check, error handling for network and
  unknown username, internal logging instead of `print`.
- `extras.py` (`/ud`): centralized `_urban_lookup()` with timeout + raise_for_status
  + internal logging; friendly failure message; `next`/`back` callbacks now
  call `await query.answer()`, validate page bounds and give friendly error if
  list unavailable; URL params encoded via `params=`.
- `utils/http_helper.py`: default request timeout=20s via `kwargs.setdefault`.
- Simulation: Urban network failure/empty list, callback answer, GitHub network
  failure/not-found all return friendly messages and answer callbacks.

## 10. Verification and remaining blocked items (round 2)
- `python3 -m compileall -q Curse`: clean.
- `pytest -q`: 44 passed.
- `scripts/audit_commands.py`: 72 plugins, 315 commands, 456 handlers,
  214 external URLs, 0 syntax errors, 0 duplicate commands.
- `pyflakes` touched files: no new undefined names (only pre-existing star
  imports/unused/f-string notice noise).
- Callback scan: 62 callbacks; only `fonts.neko_back` has no direct
  `.answer()` because it delegates to `style_buttons(cb=True)` which answers.
- Raw-leak AST scan: only internal logging/channel references remain.
- Full simulations passed: botadmins, anime/Jikan/fillers, upscale, flood
  callbacks, admins setgtitle RPC/FloodWait/success, mass_action all modes,
  kickthefools, tagall cancel, extras/urban, github.
- Still blocked / not verifiable from sandbox:
  - Render env is missing `GENIUS_API`, `RMBG_API`, `NSFW_API_URL`/`NSFW_API_KEY`,
    `SIGHTENGINE_API_USER`/`SECRET`, `HF_TOKEN`, `YT_COOKIES_FILE`, upscale API
    keys — those optional providers stay unavailable by config, not code bug.
  - No Telegram user account here for live click-through; real-chat verification
    requires Telegram client. Live Render deployment health/startup verification
    is appended after deployment.

## 11. Live deployment verification (root-fix round 2)
- Pushed commits `3e96333`, `49e9ddb`, `3483009`, `7e6f5fb` to
  `zara/zara-pyrogram`; Render deploy `dep-dchlhsrl550s73dugpt0` built commit
  `7e6f5fb` and reached `live` at 2026-12-17 03:38:44Z.
- Health: `GET https://zara-official-bot.onrender.com/health` → HTTP 200
  `Zara bot is running`.
- Startup logs: Pyrogram v2.1.23 (Layer 184), Python 3.12.7, all plugins loaded,
  scheduler jobs `clean_my_db` + `send_wishish` scheduled,
  `Bot Started Successfully!` at 03:39:02Z.
- Log scan: 0 ERROR/Traceback/Exception entries in startup and latest logs.
