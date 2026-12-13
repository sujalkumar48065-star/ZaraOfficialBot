from Curse.database.tgdb import AsyncClient as MongoClient

from Curse import BDB_URI, DB_NAME

mongo = MongoClient(BDB_URI)
dbname = mongo[DB_NAME]
