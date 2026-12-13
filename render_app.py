"""Render entry point.

The existing Render service starts the app with ``python render_app.py``.
Keeping the same command lets us switch branches without touching the
service configuration.  The health server binds ``$PORT`` so Render's
``/health`` check succeeds, while Pyrogram runs the bot with long polling.
"""

from Curse.bot_class import app
from Curse.utils.keepalive import start_health_server

if __name__ == "__main__":
    start_health_server()
    app().run()
