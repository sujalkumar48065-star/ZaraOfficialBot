import asyncio
import time
from contextlib import suppress

from pyrogram import enums, filters
from pyrogram.enums import UserStatus
from pyrogram.errors import FloodWait, PeerIdInvalid, RPCError, UserAdminInvalid
from pyrogram.types import ChatPermissions

from Curse import LOGGER, PREFIX_HANDLER
from Curse.bot_class import app
from Curse.extras.human_read import get_readable_time
from Curse.extras.status import (
    bot_admin,
    bot_can_ban,
    user_admin,
    user_can_ban,
)
from Curse.plugins.tagall import SPAM_CHATS
from Curse.supports import get_support_staff

SUPPORT_STAFF = get_support_staff()
C_HANDLER = PREFIX_HANDLER


@app.on_message(filters.command(["unbanall", "muteall", "unmuteall"], C_HANDLER) & ~filters.private)
@bot_admin
@bot_can_ban
@user_admin
@user_can_ban
async def _mass_action(client, message):
    chat_id = message.chat.id

    if not chat_id:
        return

    SPAM_CHATS.append(chat_id)

    try:
        admin_ids = set()
        async for m in client.get_chat_members(chat_id, filter=enums.ChatMembersFilter.ADMINISTRATORS):
            admin_ids.add(m.user.id)

        protected = set(SUPPORT_STAFF) | admin_ids

        if message.command[0] == "unbanall":
            start = time.time()
            async for m in client.get_chat_members(chat_id, filter=enums.ChatMembersFilter.BANNED):
                if chat_id not in SPAM_CHATS:
                    break
                while True:
                    if chat_id not in SPAM_CHATS:
                        break
                    try:
                        await client.unban_chat_member(chat_id, m.user.id)
                        await message.reply_text(
                            f"ᴜɴʙᴀɴɪɴɢ ᴀʟʟ ᴍᴄ ɪɴ ᴛʜɪs ɢʀᴏᴜᴘ {m.user.mention}"
                        )
                        await asyncio.sleep(3)
                        break
                    except FloodWait as fw:
                        LOGGER.warning("unbanall FloodWait %ss in %s", fw.value, chat_id)
                        await asyncio.sleep(fw.value + 1)
                    except UserAdminInvalid:
                        LOGGER.info(
                            "unbanall skipped admin/owner %s in %s", m.user.id, chat_id
                        )
                        break
                    except PeerIdInvalid:
                        LOGGER.info(
                            "unbanall skipped invalid peer %s in %s", m.user.id, chat_id
                        )
                        break
                    except RPCError as exc:
                        LOGGER.error(
                            "unbanall failed for %s in %s: %s",
                            m.user.id,
                            chat_id,
                            exc,
                        )
                        break
                    except Exception:
                        LOGGER.error(
                            "unbanall unexpected error for %s in %s",
                            m.user.id,
                            chat_id,
                            exc_info=True,
                        )
                        break
            end = get_readable_time((time.time() - start))
            await message.reply_text(
                f"**ᴛɪᴍᴇ ᴛᴀᴋᴇɴ ᴛᴏ ᴜɴʙᴀɴ ᴀʟʟ ᴍᴇᴍʙᴇʀs ɪɴ ᴛʜɪs ɢʀᴏᴜᴘ**\n **ᴛɪᴍᴇ** »  `{end}`"
            )

        if message.command[0] == "muteall":
            text = await message.reply("**ᴍᴜᴛɪɴɢ ᴀʟʟ ᴜsᴇʀs**......")
            async for member in client.get_chat_members(chat_id):
                if chat_id not in SPAM_CHATS:
                    break
                uid = member.user.id
                if uid in protected:
                    continue
                while True:
                    if chat_id not in SPAM_CHATS:
                        break
                    try:
                        await client.restrict_chat_member(
                            chat_id,
                            uid,
                            ChatPermissions(can_send_messages=False),
                        )
                        break
                    except FloodWait as fw:
                        LOGGER.warning("muteall FloodWait %ss in %s", fw.value, chat_id)
                        await asyncio.sleep(fw.value + 1)
                    except UserAdminInvalid:
                        LOGGER.info(
                            "muteall skipped admin/owner %s in %s", uid, chat_id
                        )
                        break
                    except PeerIdInvalid:
                        LOGGER.info(
                            "muteall skipped invalid peer %s in %s", uid, chat_id
                        )
                        break
                    except RPCError as exc:
                        LOGGER.error(
                            "muteall failed for %s in %s: %s", uid, chat_id, exc
                        )
                        break
                    except Exception:
                        LOGGER.error(
                            "muteall unexpected error for %s in %s",
                            uid,
                            chat_id,
                            exc_info=True,
                        )
                        break
            await asyncio.sleep(3)
            await text.edit("**ᴍᴜᴛᴇᴅ ᴀʟʟ ᴍᴇᴍʙᴇʀs ɪɴ ᴛʜɪs ɢʀᴏᴜᴘ.**")

        if message.command[0] == "unmuteall":
            text = await message.reply("**unᴍᴜᴛɪɴɢ ᴀʟʟ ᴜsᴇʀs**......")
            async for m in client.get_chat_members(chat_id, filter=enums.ChatMembersFilter.RESTRICTED):
                if chat_id not in SPAM_CHATS:
                    break
                while True:
                    if chat_id not in SPAM_CHATS:
                        break
                    try:
                        await client.unban_chat_member(chat_id, m.user.id)
                        break
                    except FloodWait as fw:
                        LOGGER.warning("unmuteall FloodWait %ss in %s", fw.value, chat_id)
                        await asyncio.sleep(fw.value + 1)
                    except UserAdminInvalid:
                        LOGGER.info(
                            "unmuteall skipped admin/owner %s in %s", m.user.id, chat_id
                        )
                        break
                    except PeerIdInvalid:
                        LOGGER.info(
                            "unmuteall skipped invalid peer %s in %s",
                            m.user.id,
                            chat_id,
                        )
                        break
                    except RPCError as exc:
                        LOGGER.error(
                            "unmuteall failed for %s in %s: %s",
                            m.user.id,
                            chat_id,
                            exc,
                        )
                        break
                    except Exception:
                        LOGGER.error(
                            "unmuteall unexpected error for %s in %s",
                            m.user.id,
                            chat_id,
                            exc_info=True,
                        )
                        break
            await asyncio.sleep(3)
            await text.edit("**unᴍᴜᴛᴇᴅ ᴀʟʟ ᴍᴇᴍʙᴇʀs ɪɴ ᴛʜɪs ɢʀᴏᴜᴘ**.")
    finally:
        with suppress(ValueError):
            while chat_id in SPAM_CHATS:
                SPAM_CHATS.remove(chat_id)


@app.on_message(filters.command(["kickthefools"], C_HANDLER) & ~filters.private)
@bot_admin
@bot_can_ban
@user_admin
@user_can_ban
async def _kickthefools(client, message):
    text = await message.reply(
        "ᴋɪᴄᴋɪɴɢ ᴍᴇᴍʙᴇʀs ᴡʜᴏ ᴡᴇʀᴇ ɪɴᴀᴄᴛɪᴠᴇ ғᴏʀ ᴀ ᴍᴏɴᴛʜ ɪɴ ᴛʜɪs ɢʀᴏᴜᴘ"
    )
    chat_id = message.chat.id
    fools = []
    admins = set()
    start = time.time()
    async for m in client.get_chat_members(chat_id, filter=enums.ChatMembersFilter.ADMINISTRATORS):
        admins.add(m.user.id)

    async for member in client.get_chat_members(chat_id):
        user = member.user
        if user.status == UserStatus.LAST_MONTH and user.id not in admins:
            fools.append(user.id)

    if not fools:
        await text.edit("ᴛʜᴇʀᴇ ᴀʀᴇɴ'ᴛ ᴀɴʏ ғᴏᴏʟs ɪɴ ᴛʜɪs ɢʀᴏᴜᴘ")
    else:
        for uid in fools:
            while True:
                try:
                    await client.ban_chat_member(chat_id, uid)
                    await client.unban_chat_member(chat_id, uid)
                    break
                except FloodWait as fw:
                    LOGGER.warning(
                        "kickthefools FloodWait %ss in %s", fw.value, chat_id
                    )
                    await asyncio.sleep(fw.value + 1)
                except (UserAdminInvalid, PeerIdInvalid) as exc:
                    LOGGER.info(
                        "kickthefools skipped %s in %s: %s", uid, chat_id, exc
                    )
                    break
                except RPCError as exc:
                    LOGGER.error(
                        "kickthefools failed for %s in %s: %s", uid, chat_id, exc
                    )
                    break
                except Exception:
                    LOGGER.error(
                        "kickthefools unexpected error for %s in %s",
                        uid,
                        chat_id,
                        exc_info=True,
                    )
                    break
        end = get_readable_time((time.time() - start))
        await text.delete()
        await message.reply_text(
            f"ᴋɪᴄᴋᴇᴅ {len(fools)} ᴍᴇᴍʙᴇʀs ɪɴ ᴛʜɪs ɢʀᴏᴜᴘ ɪɴ ᴛʜɪs ɢʀᴏᴜᴘ ᴡʜᴏ ᴡᴇʀᴇ ɪɴᴀᴄᴛɪᴠᴇ ғᴏʀ ᴀ ᴍᴏɴᴛʜ.\n ᴛɪᴍᴇ ᴛᴏᴏᴋ : {end}"
        )


__PLUGIN__ = "Mass Action"

__HELP__ = """
⸢ᴀ ᴍᴀss ᴀᴄᴛɪᴏɴ ᴍᴏᴅᴜʟᴇ. ʏᴏᴜ ᴄᴀɴ ᴏɴʟʏ ᴜsᴇ ᴛʜᴇsᴇ ᴄᴏᴍᴍᴀɴᴅs ɪɴ ɢʀᴏᴜᴘs ɴᴏᴛ ɪɴ ᴘʀɪᴠᴀᴛᴇ.⸥

๏ /unbanall - ᴜɴʙᴀɴ ᴀʟʟ ᴍᴇᴍʙᴇʀs ɪɴ ᴀ ɢʀᴏᴜᴘ.
๏ /muteall - ᴍᴜᴛᴇ ᴀʟʟ ᴍᴇᴍʙᴇʀs ɪɴ ᴀ ɢʀᴏᴜᴘ.
๏ /unmuteall - ᴜɴᴍᴜᴛᴇ ᴀʟʟ ᴍᴇᴍʙᴇʀs ɪɴ ᴀ ɢʀᴏᴜᴘ.
๏ /cancel : ᴄᴀɴᴄᴇʟ ᴛʜᴇ ᴏɴɢᴏɪɴɢ ᴘʀᴏᴄᴇss.
"""
