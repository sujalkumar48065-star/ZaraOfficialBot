from pyrogram import filters

from Curse import LOGGER
from Curse.bot_class import app
from Curse.database.toggle_mongo import is_meme_on, meme_off, meme_on
from Curse.extras.https import fetch
from Curse.utils.custom_filters import admin_filter

subreddit_mapping = {
    "memes": "Animemes",
    "dank": "dankmemes",
    "wmeme": "wholesomememes",
    "pewds": "PewdiepieSubmissions",
    "fbi": "FBI_Memes",
    "shitposting": "shitposting",
    "cursed": "cursedcomments",
}


async def get_random_meme(subreddit):
    meme_url = f"https://meme-api.com/gimme/{subreddit}"
    response = await fetch.get(meme_url)
    if response and response.status_code == 200:
        data = response.json()
        return data
    else:
        return None


@app.on_message(filters.command(list(subreddit_mapping.keys())))
async def mimi(client, message):
    chat_id = message.chat.id
    functionality_enabled = await is_meme_on(chat_id)

    if not functionality_enabled:
        return await message.reply_text(
            "Meme mode is off here. An admin can enable it with /mememode on"
        )

    command = message.command[0].lower()
    subreddit = subreddit_mapping.get(command)
    if not subreddit:
        return await message.reply_text("That meme command isn't available.")

    try:
        meme_data = await get_random_meme(subreddit)
        if not meme_data:
            return await message.reply_text("Couldn't fetch a meme right now. Try again later.")
        if meme_data.get("nsfw"):
            return await message.reply_text(
                "That post was filtered for safety. Try the command again."
            )

        media_url = meme_data.get("url")
        title = (meme_data.get("title") or "Meme")[:1024]
        previews = meme_data.get("preview") or []
        if previews:
            media_url = previews[-1]

        if not media_url:
            return await message.reply_text("Couldn't fetch a meme right now. Try again later.")

        lower = media_url.lower().split("?")[0]
        if lower.endswith((".mp4", ".webm")):
            try:
                await client.send_video(chat_id, video=media_url, caption=title)
                return
            except Exception:  # noqa: BLE001
                pass
        if lower.endswith(".gif"):
            try:
                await client.send_animation(chat_id, animation=media_url, caption=title)
                return
            except Exception:  # noqa: BLE001
                pass
        try:
            await client.send_photo(chat_id, photo=media_url, caption=title)
        except Exception:  # noqa: BLE001
            await message.reply_text(
                f"**{title}**\n\nOpen the post: {meme_data.get('postLink') or media_url}"
            )
    except Exception as exc:  # noqa: BLE001
        LOGGER.error("Meme fetch failed: %s", exc)
        await message.reply_text("Couldn't fetch a meme right now. Try again later.")


@app.on_message(filters.command(["mememode"]) & admin_filter)
async def toggle_functionality(client, message):
    chat_id = message.chat.id

    if len(message.command) < 2:
        await client.send_message(chat_id, "Usage: /mememode [on|off]")
        return

    option = message.command[1].lower()

    functionality_enabled = await is_meme_on(chat_id)

    if option == "on":
        if functionality_enabled:
            await client.send_message(chat_id, "Mememode is already enabled.")
        else:
            await meme_on(chat_id)
            await client.send_message(chat_id, "Mememode functionalities enabled.")
    elif option == "off":
        if not functionality_enabled:
            await client.send_message(chat_id, "Mememode is already disabled.")
        else:
            await meme_off(chat_id)
            await client.send_message(chat_id, "Mememode functionalities disabled.")
    else:
        await client.send_message(chat_id, "Invalid option. Use either 'on' or 'off'.")


__PLUGIN__ = "Memes"
__HELP__ = """
**Memes**

• `/memes`, `/dank`, `/wmeme`, `/pewds`, `/fbi`, `/shitposting`, `/cursed`
  — fetch a random meme from that community

• `/mememode on|off` — allow or block meme commands in this chat (admins)
"""
