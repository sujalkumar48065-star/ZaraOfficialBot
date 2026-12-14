import glob
import io
import os
import random
import uuid

from PIL import Image, ImageDraw, ImageFont
from pyrogram import filters

from Curse import LOGGER, SUPPORT_GROUP
from Curse.bot_class import app
from Curse.extras.https import fetch
from Curse.vars import Config

LOGO_LINKS = [
    "https://telegra.ph/file/08c5fbe14cc4b13d1de05.jpg",
    "https://telegra.ph/file/9cc1e4b24bfa13873bd66.jpg",
    "https://telegra.ph/file/627105074f0456f42058b.jpg",
    "https://telegra.ph/file/62b712f741382d3c171cd.jpg",
    "https://telegra.ph/file/496651e0d5e4d22b8f72d.jpg",
    "https://telegra.ph/file/6619d0eee2c35e022ee74.jpg",
    "https://telegra.ph/file/f72fcb27c9b1e762d184b.jpg",
    "https://telegra.ph/file/00b9ebbb816285d9a59f9.jpg",
    "https://telegra.ph/file/ad92e1c829d14afa25cf2.jpg",
    "https://telegra.ph/file/eafd526d9dcc164d7269f.jpg",
    "https://telegra.ph/file/2d288450ebecc500addbd.jpg",
    "https://telegra.ph/file/9715353976a99becd7632.jpg",
    "https://telegra.ph/file/70789cd69114939a78242.jpg",
    "https://telegra.ph/file/1566bd334f00645cfa993.jpg",
    "https://telegra.ph/file/9727c37bb8c633208b915.jpg",
    "https://telegra.ph/file/b9b3f80dc4635faaeb472.jpg",
    "https://telegra.ph/file/d64be0a98f441a33d2aef.jpg",
    "https://telegra.ph/file/e2c59ac97a900bab5ad7d.jpg",
    "https://telegra.ph/file/8d4082052b4bd0a8cc862.jpg",
    "https://telegra.ph/file/aa64389b70e0de02d18c5.jpg",
    "https://telegra.ph/file/2f75d964a59a3a4ae90e0.jpg",
    "https://telegra.ph/file/6279bb4be7e48da194353.jpg",
    "https://telegra.ph/file/803e7dd9fafdb086bce4a.jpg",
    "https://telegra.ph/file/828730cd4d73333eaf129.jpg",
    "https://telegra.ph/file/36c9321161d49c4b3d671.jpg",
    "https://telegra.ph/file/ebeae90b99fe482d11784.jpg",
    "https://telegra.ph/file/57fb7a6df3d666878c6f3.jpg",
    "https://telegra.ph/file/03bdaf253c43fc97adbbe.jpg",
    "https://telegra.ph/file/0b83432e72bb0ce0ed0f1.jpg",
    "https://telegra.ph/file/23276d7f831611e347a7c.jpg",
    "https://telegra.ph/file/4606e5c76a4a6c893a721.png",
    "https://telegra.ph/file/2b4718637a7396e3b23d9.jpg",
    "https://telegra.ph/file/00fdb4e3a06a6f6e81c35.jpg",
    "https://telegra.ph/file/e2fbfce637048d2e042da.jpg",
    "https://telegra.ph/file/29d3c7c297c40a17cde4b.jpg",
    "https://telegra.ph/file/daae7def66cb1d1aefa23.jpg",
    "https://telegra.ph/file/0794ddfefdc770646c478.jpg",
    "https://telegra.ph/file/1daa50b9d3e26a5509cc2.png",
    "https://telegra.ph/file/b88d6e78e206eb73e2e54.jpg",
    "https://telegra.ph/file/56f7b34cae98a491e2b35.jpg",
    "https://telegra.ph/file/e764f0b3e2ecc56167803.jpg",
    "https://telegra.ph/file/289f9cebe37f31a943f98.jpg",
    "https://telegra.ph/file/41c5b44c4f5978828b5b5.jpg",
    "https://telegra.ph/file/9cdce279bdf240a933c14.jpg",
    "https://telegra.ph/file/f20424687f94e9c285133.jpg",
    "https://telegra.ph/file/6d222dcaf9ba1072c6062.jpg",
    "https://telegra.ph/file/6221afc84b357ed0d1fc5.jpg",
    "https://telegra.ph/file/499bb1117771d8c020038.jpg",
    "https://telegra.ph/file/ae31845d1df2c4a84915b.png",
    "https://telegra.ph/file/5e53f0257ff12a7b0737a.png",
    "https://telegra.ph/file/a613600a9f9f8ee29f0f7.jpg",
    "https://telegra.ph/file/129c14fada1a8c0b151f5.jpg",
    "https://telegra.ph/file/c7552ed4246ccd8efd301.jpg",
    "https://telegra.ph/file/11585459a3950de7f307c.png",
    "https://telegra.ph/file/b7229017ffee2d814c646.jpg",
    "https://telegra.ph/file/f7d946d8caaa21bf96dbf.jpg",
    "https://telegra.ph/file/c476583ff55e1947461ad.jpg",
    "https://telegra.ph/file/9e447fcaf3c66ddefb603.jpg",
    "https://telegra.ph/file/093836a52cb166f161819.jpg",
    "https://telegra.ph/file/678ff9bb3405158a9155e.jpg",
    "https://telegra.ph/file/3f97672eb7b50426d15ff.jpg",
    "https://telegra.ph/file/13d53b03a48448156564c.jpg",
    "https://telegra.ph/file/8bd2b561b4c1f7164f934.png",
    "https://telegra.ph/file/ff05c19f228ab2ed3d39d.jpg",
    "https://telegra.ph/file/cdc66f16fbfb75971df2f.jpg",
    "https://telegra.ph/file/78ffc400d4f3236b00e6b.jpg",
    "https://telegra.ph/file/89d32e5bbf084a376c803.jpg",
    "https://telegra.ph/file/b5d7dbcdce241013a061b.jpg",
    "https://telegra.ph/file/c6b0720b9f765809ea20a.jpg",
    "https://telegra.ph/file/df7e648f2e68ff8e1a1e6.jpg",
    "https://telegra.ph/file/5148f764cbc4700519909.jpg",
    "https://telegra.ph/file/f18f71167f9318ea28571.jpg",
    "https://telegra.ph/file/47ccb13820d6fc54d872b.jpg",
    "https://telegra.ph/file/8a14ecd2347ef88e81201.jpg",
    "https://telegra.ph/file/b29d8956ae249773b0ec7.png",
    "https://telegra.ph/file/b958155e1e8e9ab9a0416.jpg",
    "https://telegra.ph/file/258c02c002e89287d5d9b.jpg",
    "https://telegra.ph/file/d2abc99773a9d4954c2ba.jpg",
]


def _text_size(draw, text, font):
    if hasattr(draw, "textbbox"):
        left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
        return right - left, bottom - top
    return draw.textsize(text, font=font)


async def _fetch_background():
    for _ in range(8):
        url = random.choice(LOGO_LINKS)
        try:
            response = await fetch.get(url)
            if response.status_code == 200 and len(response.content) > 1000:
                return Image.open(io.BytesIO(response.content))
        except Exception:  # noqa: BLE001
            continue
    return None


@app.on_message(filters.command("logo"))
async def lego(client, message):
    parts = (message.text or "").split(None, 1)
    text = parts[1].strip() if len(parts) > 1 else ""
    if not text:
        return await message.reply("Please give me a text for the logo.")
    if len(text) > 40:
        return await message.reply("That text is too long. Keep it under 40 characters.")

    status = await message.reply("Generating your logo...")
    fname = f"logo_{uuid.uuid4().hex}.png"
    try:
        img = await _fetch_background()
        if img is None:
            return await status.edit("The logo gallery is unavailable right now. Please try again.")

        draw = ImageDraw.Draw(img)
        width, height = img.size
        fonts = glob.glob("./Curse/extras/Logo/*")
        if not fonts:
            return await status.edit("The logo fonts are missing on this server.")
        font = ImageFont.truetype(random.choice(fonts), 120)
        text_width, text_height = _text_size(draw, text, font)

        x = (width - text_width) / 2
        y = (height - text_height) / 2
        draw.text((x, y), text, font=font, fill="white", stroke_width=1, stroke_fill="black")

        img.save(fname, "PNG")
        credit = f"@{Config.BOT_USERNAME}" if Config.BOT_USERNAME else Config.BOT_NAME
        await message.reply_photo(photo=fname, caption=f"Made by **{credit}**")
        await status.delete()
    except Exception as exc:  # noqa: BLE001
        LOGGER.error("Logo generation failed: %s", exc)
        support = f"@{SUPPORT_GROUP}" if SUPPORT_GROUP else "support"
        await status.edit(f"Logo generation failed. Please try again, or report it to {support}.")
    finally:
        if os.path.exists(fname):
            try:
                os.remove(fname)
            except OSError:
                pass


__PLUGIN__ = "Logo"
__HELP__ = """
**Logo Maker**

• `/logo <text>` — draw your text on a random background

Example: `/logo Zara`
"""
