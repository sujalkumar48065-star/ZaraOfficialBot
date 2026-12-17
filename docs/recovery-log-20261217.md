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
