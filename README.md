# Zara

[![Python](https://img.shields.io/badge/python-3.10-blue)](https://www.python.org/)
[![Pyrogram](https://img.shields.io/badge/telegram-pyrogram-green)](https://pyrogram.org/)
[![Render](https://img.shields.io/badge/deploy-render-46E3B7)](https://render.com/)
[![License](https://img.shields.io/badge/license-GPL--3.0-lightgrey)](https://www.gnu.org/licenses/gpl-3.0.en.html)

`Zara` is a Telegram group-management bot built with Python and Pyrogram. It includes moderation tools, notes, filters, warnings, admin utilities, anime helpers, AI chat support, and a clean video-based start menu.

## Highlights

- Group moderation: bans, mutes, warnings, locks, reports, approvals, blacklist, rules, and admin tools.
- Community tools: notes, filters, birthday messages, welcome helpers, AFK, tagging, and utility commands.
- AI features: human-like chatbot with Groq, xAI, OpenAI, or OpenRouter, plus safe local fallbacks.
- Media experience: local start image with a video fallback, coloured inline buttons, and safe SFW media search.
- Deployment-ready: Dockerfile, Render blueprint, and a health endpoint are included.
- Telegram-channel storage: group settings, notes, warnings, disabled commands, and bot state are saved as a gzipped snapshot in a private channel. No MongoDB server is required.

## Start Menu

The default `/start` menu uses direct Telegram buttons:

```text
Add me to your group
Help
Support | Channel
```

The bot controls the button text, layout, callback actions, and direct links. Buttons use Telegram Bot API colours (primary, success, danger) through the raw HTTPS helper, because the MTProto client does not expose Bot API 9.4 button styles.

## Deploy On Render

1. Fork or clone this repository.
2. Create a Render Blueprint or Web Service from the GitHub repo.
3. Render uses `render_app.py` and the included `Dockerfile`.
4. Add the required environment variables.
5. Deploy the service.

Render start command:

```bash
python render_app.py
```

The same code also runs directly with `python -m Curse` (Docker, VPS, local).

## Required Variables

Set these in Render before starting the bot:

```env
ENV=ANYTHING
BOT_TOKEN=
API_ID=
API_HASH=
OWNER_ID=
MESSAGE_DUMP=
TG_DB_CHANNEL_ID=
DB_NAME=zara
```

Important notes:

- `BOT_TOKEN` must be the full token from `@BotFather`.
- `API_ID` and `API_HASH` come from `https://my.telegram.org`.
- `MESSAGE_DUMP` must be a supergroup or channel id starting with `-100`.
- The bot must be added to `MESSAGE_DUMP` and allowed to send messages.
- `TG_DB_CHANNEL_ID` is where the database snapshot is stored. It defaults to `MESSAGE_DUMP`.
- The bot must be an administrator in that channel with permission to post and pin messages.
- No MongoDB server, Atlas account, or `DB_URI` is needed.

## Optional Variables

Admin and support:

```env
DEV_USERS=
SUDO_USERS=
WHITELIST_USERS=
SUPPORT_GROUP=YourMoreBotsChannel
SUPPORT_CHANNEL=YourMoreBotsChannel
PREFIX_HANDLER=/ !
TIME_ZONE=Asia/Kolkata
WORKERS=8
```

AI and extras:

```env
XAI_API_KEY=
XAI_BASE_URL=https://api.groq.com/openai/v1
XAI_MODEL=openai/gpt-oss-120b
OPENAI_API_KEY=
OPENROUTER_API_KEY=
CHATBOT_DB_URI=
CHATBOT_DB_NAME=zara
BDB_URI=tgdb
GENIUS_API=
RMBG_API=
QUOTLY_API_URL=https://quote.yuri.ly/generate.png
UPSCALE_API_URL=
UPSCALE_API_KEY=
NSFW_API_URL=
NSFW_API_KEY=
SIGHTENGINE_API_USER=
SIGHTENGINE_API_SECRET=
HF_TOKEN=
```

For lyrics, only `GENIUS_API` is used. Genius Client ID and Client Secret are not needed.

- The chatbot works with any one of `XAI_API_KEY`, `OPENAI_API_KEY`, or `OPENROUTER_API_KEY`.
- `/rmbg` needs an `RMBG_API` key from remove.bg.
- Anti-NSFW image scanning stays a safe no-op until one of `NSFW_API_URL`, Sightengine, or `HF_TOKEN` is configured.
- `/upscale` falls back to a local 2x sharp resize when no `UPSCALE_API_URL` is set.
- `/quote` uses the public `quote.yuri.ly` instance by default; override it with `QUOTLY_API_URL`.

## Local Run

Create a `.env` file from `.env.example`, then install dependencies and start the bot:

```bash
python -m pip install -r requirements.txt
python -m Curse
```

Docker:

```bash
docker build -t zara .
docker run --env-file .env zara
```

## Troubleshooting

`BOT_TOKEN is not a valid Telegram bot token`

Use the full token from `@BotFather`. Do not use a Genius token, OAuth token, client ID, or client secret.

`MESSAGE_DUMP starts wrong`

Use a Telegram supergroup or channel id that starts with `-100`.

`Cloud database restore failed`

Make sure the bot is an administrator in the channel set by `MESSAGE_DUMP` / `TG_DB_CHANNEL_ID` and can pin messages. The first start begins with an empty store; the first snapshot is pinned automatically.

`Telegram login failed`

Check `BOT_TOKEN`, `API_ID`, and `API_HASH` in Render. Redeploy after editing variables.

`Lyrics command does not work`

Set `GENIUS_API` to the Genius Client Access Token.

## Repository

- Support: `https://t.me/YourMoreBotsChannel`
- Updates: `https://t.me/YourMoreBotsChannel`

## License

This project is released under the GNU General Public License v3.0.
