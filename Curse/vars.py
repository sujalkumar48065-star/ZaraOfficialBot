from os import getcwd
from re import fullmatch

from prettyconf import Configuration
from prettyconf.loaders import EnvFile, Environment


def _get_str(name, default=None, required=False):
    value = config(name, default=default)
    if isinstance(value, str):
        value = value.strip().strip('"').strip("'")
    if value in (None, ""):
        if required:
            raise RuntimeError(f"{name} environment variable is required")
        return default
    return value


def _get_bot_token(name):
    token = _get_str(name, required=True)
    placeholders = {"your_bot_token", "bot_token", "none", "null"}
    if token.lower() in placeholders or "..." in token:
        raise RuntimeError(
            f"{name} is a placeholder. Create a bot token with @BotFather and set the full token in Railway."
        )
    if not fullmatch(r"\d{5,12}:[A-Za-z0-9_-]{30,}", token):
        raise RuntimeError(
            f"{name} is not a valid Telegram bot token. Use the full @BotFather token like 123456789:AA..."
        )
    return token


def _get_int(name, default=0, required=False):
    value = _get_str(name, default=None if required else str(default), required=required)
    if value in (None, ""):
        return default
    return int(value)


def _get_int_list(name, default=""):
    raw = _get_str(name, default=default)
    if not raw:
        return []
    return [int(item) for item in raw.replace(",", " ").split() if item.strip()]


def _get_telegram_username(name, default=""):
    value = (_get_str(name, default=default) or "").strip()
    for prefix in ("https://t.me/", "http://t.me/", "t.me/"):
        if value.startswith(prefix):
            value = value[len(prefix):]
            break
    return value.strip("/").lstrip("@")


class SupportClass:
    def __init__(self, name):
        self.name = name

    def get_name(self):
        return self.name

env_file = f"{getcwd()}/.env"
config = Configuration(loaders=[Environment(), EnvFile(filename=env_file)])

class Config:
    """Config class for variables."""
    LOGGER = True
    BOT_TOKEN = _get_bot_token("BOT_TOKEN")
    API_ID = _get_int("API_ID", required=True)
    API_HASH = _get_str("API_HASH", required=True)
    OWNER_ID = _get_int("OWNER_ID", default=0)
    MESSAGE_DUMP = _get_int("MESSAGE_DUMP", required=True)
    DEV_USERS = _get_int_list("DEV_USERS")
    SUDO_USERS = _get_int_list("SUDO_USERS")
    WHITELIST_USERS = _get_int_list("WHITELIST_USERS")
    GENIUS_API_TOKEN = _get_str("GENIUS_API")
    RMBG_API = _get_str("RMBG_API")
    DB_URI = _get_str("DB_URI", default="")
    DB_NAME = _get_str("DB_NAME", default="zara")
    BDB_URI = _get_str("BDB_URI", default="tgdb")
    TG_DB_CHANNEL_ID = _get_int("TG_DB_CHANNEL_ID", default=MESSAGE_DUMP)
    TG_DB_SYNC_INTERVAL = _get_int("TG_DB_SYNC_INTERVAL", default=120)
    NO_LOAD = _get_str("NO_LOAD", default="").split()
    PREFIX_HANDLER = _get_str("PREFIX_HANDLER", default="/ !").split()
    SUPPORT_GROUP = _get_telegram_username("SUPPORT_GROUP")
    SUPPORT_CHANNEL = _get_telegram_username("SUPPORT_CHANNEL")
    SUPPORT_USERNAME = _get_telegram_username("ZARA_SUPPORT_USERNAME")
    SUPPORT_INVITE = _get_str("ZARA_SUPPORT_INVITE", default="")
    DEVELOPER_USERNAME = _get_telegram_username("ZARA_DEVELOPER_USERNAME") or _get_telegram_username(
        "OWNER_USERNAME"
    )
    UPDATE_CHANNEL_URL = _get_str("ZARA_UPDATE_CHANNEL_URL", default="")
    UPDATE_CHANNEL_LABEL = _get_str("ZARA_UPDATE_CHANNEL_LABEL", default="Updates")
    WORKERS = _get_int("WORKERS", default=8)
    TIME_ZONE = _get_str("TIME_ZONE", default="Asia/Kolkata")
    BOT_USERNAME = _get_str("BOT_USERNAME")
    BOT_ID = _get_str("BOT_ID")
    BOT_NAME = "Zara"
    owner_username = _get_str("OWNER_USERNAME", default="")


class Development(Config):
    """Backward-compatible local config; values still come from env or .env."""
