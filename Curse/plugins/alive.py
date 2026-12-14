import random
from sys import version_info
from time import time, gmtime, strftime

from pyrogram import __version__ as pver
from pyrogram import filters
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from Curse import SUPPORT_CHANNEL, SUPPORT_GROUP, UPTIME
from Curse.bot_class import app
from Curse import PREFIX_HANDLER as COMMAND_HANDLER
from Curse.vars import Config

UPTIME = time()

MAGIC_PICS = [
    "https://i.imgur.com/0qK7TAN.jpg",
    "https://i.imgur.com/1Au8gdf.jpg",
    "https://i.imgur.com/28hFQeU.jpg",
    "https://i.imgur.com/3VMVF9y.jpg",
    "https://i.imgur.com/6Fm1vdw.jpg",
]

MAGIC_QUOTES = [
    " **“Magic is not a tool, it’s a responsibility.”** – Dumbledore",
    " **“I'm not just alive, I'm enchantingly operational!”**",
    " **“Even Voldemort can’t shut me down.”**",
    " **“Ready to fly on my Firebolt anytime!”**",
    " **“Magic is real. And so am I.”**",
]

def _telegram_url(username, query=""):
    username = (username or "").lstrip("@")
    return f"https://t.me/{username}{query}" if username else "https://t.me/"


def alive_buttons():
    return [
        [
            InlineKeyboardButton(" Support", url=_telegram_url(SUPPORT_GROUP)),
            InlineKeyboardButton(" Updates", url=_telegram_url(SUPPORT_CHANNEL)),
        ],
        [
            InlineKeyboardButton(" Add to Group", url=_telegram_url(Config.BOT_USERNAME, "?startgroup=true")),
        ],
    ]

@app.on_message(filters.command(["alive", "zinda", "zinda_ho"], COMMAND_HANDLER), group=4678)
async def golden_alive(_, m: Message):
    await m.delete()
    uptime = strftime("%Hh %Mm %Ss", gmtime(time() - UPTIME))
    python_ver = f"{version_info.major}.{version_info.minor}.{version_info.micro}"

    await m.reply_photo(
        photo=random.choice(MAGIC_PICS),
        caption=f"""
 {Config.BOT_NAME} is ALIVE!

 **Bot Name:** [{Config.BOT_NAME}]({_telegram_url(Config.BOT_USERNAME)})
 **Status:** ` Magic Online & Flowing`
 **Uptime:** `{uptime}`
 **Python:** `{python_ver}`
 **Pyrogram:** `{pver}`

{random.choice(MAGIC_QUOTES)}

 **Use `/help` to browse spells and commands.**
""",
        reply_markup=InlineKeyboardMarkup(alive_buttons()),
    )


__PLUGIN__ = "Alive"
__HELP__ = """
**Alive / Uptime**

• `/alive` — show Zara's status card with uptime, Python, and Pyrogram versions
• `/zinda`, `/zinda_ho` — same as /alive
"""
