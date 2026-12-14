from Curse.database.dbname import dbname

dwelcomedb = dbname.dwelcome
fungamesdb = dbname.fungames
mememodedb = dbname.meme
nekomodedb = dbname.nekomode
antinsfwdb = dbname.antinsfw

async def is_antinsfw_on(chat_id: int) -> bool:
    chat = await antinsfwdb.find_one({"chat_id_toggle": chat_id})
    return bool(chat)


async def antinsfw_on(chat_id: int):
    if await is_antinsfw_on(chat_id):
        return
    return await antinsfwdb.insert_one({"chat_id_toggle": chat_id})


async def antinsfw_off(chat_id: int):
    return await antinsfwdb.delete_one({"chat_id_toggle": chat_id})


async def is_nekomode_on(chat_id: int) -> bool:
    chat = await nekomodedb.find_one({"chat_id_toggle": chat_id})
    return not bool(chat)


async def nekomode_on(chat_id: int) -> bool:
    await nekomodedb.delete_one(
        {"chat_id_toggle": chat_id}
    )  # Delete the chat ID from the database


async def nekomode_off(chat_id: int):
    await nekomodedb.insert_one(
        {"chat_id_toggle": chat_id}
    )  # Insert the chat ID into the database


async def is_dwelcome_on(chat_id: int) -> bool:
    chat = await dwelcomedb.find_one({"chat_id_toggle": chat_id})
    return not bool(chat)


async def dwelcome_on(chat_id: int) -> bool:
    await dwelcomedb.delete_one(
        {"chat_id_toggle": chat_id}
    )  # Delete the chat ID from the database


async def dwelcome_off(chat_id: int):
    await dwelcomedb.insert_one(
        {"chat_id_toggle": chat_id}
    )  # Insert the chat ID into the database


async def is_fungames_on(chat_id: int) -> bool:
    chat = await fungamesdb.find_one({"chat_id_toggle": chat_id})
    return not bool(chat)


async def fungames_on(chat_id: int):
    await fungamesdb.delete_one({"chat_id_toggle": chat_id})


async def fungames_off(chat_id: int):
    await fungamesdb.insert_one({"chat_id_toggle": chat_id})


async def is_meme_on(chat_id: int) -> bool:
    chat = await mememodedb.find_one({"chat_id_toggle": chat_id})
    return not bool(chat)


async def meme_on(chat_id: int):
    await mememodedb.delete_one({"chat_id_toggle": chat_id})


async def meme_off(chat_id: int):
    await mememodedb.insert_one({"chat_id_toggle": chat_id})
