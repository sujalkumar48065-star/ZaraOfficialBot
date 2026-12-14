import random

from pyrogram import filters

from Curse.bot_class import app as pbot

CMDS = ["howall", "noob", "idiot", "beauty", "pro"]

REACTIONS = {
    "noob": "https://graph.org/file/8e4d7e3213ab240f9df0b.mp4",
    "idiot": "https://graph.org/file/71b56eee6b5f4b46d89bb.mp4",
    "beauty": "https://graph.org/file/5f2e2de605dabcba88250.mp4",
    "pro": "https://graph.org/file/4148eee2228b6932b87d8.mp4",
}


@pbot.on_message(filters.command(CMDS), group=1582)
async def howall(_, message):
    reply = message.reply_to_message
    mention = reply.from_user.mention if reply else message.from_user.mention
    reply_func = reply if reply else message
    query = message.command[0].lower()

    if query == "howall":
        listing = "\n".join(f"{i+1}. /{name}" for i, name in enumerate(CMDS[1:]))
        return await reply_func.reply_text(f"**Available fun reactions:**\n{listing}")

    number = random.randint(0, 100)
    caption = f"**{mention} you are {number}% {query}**"
    url = REACTIONS.get(query)
    if url:
        return await reply_func.reply_animation(animation=url, caption=caption)
    return await reply_func.reply_text(caption)


__PLUGIN__ = "Howall"
__HELP__ = """
 **Howall**

Fun percentage reactions.

• `/howall` — list the reactions
• `/noob` • `/idiot` • `/beauty` • `/pro`
"""
