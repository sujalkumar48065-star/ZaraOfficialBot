from Curse.bot_class import app
from Curse.utils.keepalive import start_health_server

try:
    import uvloop
except ImportError:
    uvloop = None

if __name__ == "__main__":
    if uvloop:
        uvloop.install()
    start_health_server()
    app().run()
