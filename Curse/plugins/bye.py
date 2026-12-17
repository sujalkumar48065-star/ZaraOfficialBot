from pyrogram import filters
import uuid
import math
import os
import requests

from Curse.bot_class import app

@app.on_message(filters.left_chat_member)
async def _left_mem(client, message):
    user_id = message.left_chat_member.id

    # Get user information
    user = await client.get_users(user_id)
    first_name = user.first_name
    last_name = user.last_name or ""
    user_link = f"[{first_name} {last_name}](tg://user?id={user_id})"

    video_url = "https://graph.org/file/8e4d7e3213ab240f9df0b.mp4"

    text = f"Good bye {user_link}"

    try:
        await client.send_video(
            chat_id=message.chat.id,
            video=video_url,
            caption=text
        )
    except Exception:  # noqa: BLE001 - chat may forbid videos / slowmode
        await client.send_message(chat_id=message.chat.id, text=text)
