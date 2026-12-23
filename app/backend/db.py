"""Storage for users, sessions, scans (jobs), agent traces and reports.

- MONGO_URI set   -> MongoDB (needs pymongo; start the server from .venv).
- MONGO_URI empty -> a local JSON file, app/data/db.json. Fine for development and tests.

Both stores have the same methods, so the rest of the app does not care which one is used.
Documents use our own string "id" field (not Mongo's _id).

Collections: users, sessions, scans, traces, reports.
"""
import json
import threading
import time
from datetime import datetime, timedelta, timezone

from config import DATA_DIR, settings
from logs import log

TRACE_DAYS = 14


class JsonStore:
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        self.data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, default=str), encoding="utf-8")
        tmp.replace(self.path)   # replace in one step, so a crash never leaves half a file

    @staticmethod
    def _match(doc, query):
        return all(doc.get(k) == v for k, v in query.items())

    def insert(self, collection, doc):
        with self.lock:
            self.data.setdefault(collection, []).append(json.loads(json.dumps(doc, default=str)))
            self._save()

    def find_one(self, collection, query):
        with self.lock:
            return next((json.loads(json.dumps(d)) for d in self.data.get(collection, []) if self._match(d, query)), None)

    def find(self, collection, query, fields=None, sort="created", desc=True):
        """`fields` limits which keys come back (to keep lists small). Default: newest first."""
        with self.lock:
            docs = [d for d in self.data.get(collection, []) if self._match(d, query)]
            docs.sort(key=lambda d: d.get(sort) or 0, reverse=desc)
            return [{k: d.get(k) for k in fields} if fields else json.loads(json.dumps(d)) for d in docs]

    def update(self, collection, query, changes):
        with self.lock:
            for d in self.data.get(collection, []):
                if self._match(d, query):
                    d.update(json.loads(json.dumps(changes, default=str)))
            self._save()

    def delete(self, collection, query):
        with self.lock:
            before = len(self.data.get(collection, []))
            self.data[collection] = [d for d in self.data.get(collection, []) if not self._match(d, query)]
            self._save()
            return before - len(self.data[collection])


class MongoStore:
    def __init__(self, uri, db_name):
        from pymongo import ASCENDING, MongoClient   # only needed when MONGO_URI is set
        started = time.time()
        client = MongoClient(uri, serverSelectionTimeoutMS=5000, connectTimeoutMS=5000)
        client.admin.command("ping")                  # fail fast with a clear error instead of hanging later
        self.db = client[db_name]
        self.db.users.create_index([("email", ASCENDING)], unique=True)
        self.db.reports.create_index([("user_id", ASCENDING), ("created", ASCENDING)])
        self.db.sessions.create_index([("id", ASCENDING)], unique=True)
        self.db.sessions.create_index([("user_id", ASCENDING)])
        self.db.sessions.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0)   # auto-delete expired sessions
        self.db.users.create_index([("google_id", ASCENDING)], sparse=True)
        self.db.users.create_index([("github_id", ASCENDING)], sparse=True)
        self.db.scans.create_index([("id", ASCENDING)], unique=True)
        self.db.scans.create_index([("user_id", ASCENDING), ("created", ASCENDING)])
        self.db.traces.create_index([("scan_id", ASCENDING), ("seq", ASCENDING)])
        self.db.traces.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0)   # auto-delete old traces
        log("db").info("connected to MongoDB database '%s' in %dms", db_name, (time.time() - started) * 1000)

    def insert(self, collection, doc):
        self.db[collection].insert_one(dict(doc))   # copy: pymongo adds _id to the dict it gets

    def find_one(self, collection, query):
        return self.db[collection].find_one(query, {"_id": 0})

    def find(self, collection, query, fields=None, sort="created", desc=True):
        projection = {"_id": 0, **({f: 1 for f in fields} if fields else {})}
        return list(self.db[collection].find(query, projection).sort(sort, -1 if desc else 1))

    def update(self, collection, query, changes):
        self.db[collection].update_many(query, {"$set": changes})

    def delete(self, collection, query):
        return self.db[collection].delete_many(query).deleted_count


def trace_expiry():
    """When a trace event should be deleted. Mongo deletes it by itself (TTL index)."""
    return datetime.now(timezone.utc) + timedelta(days=TRACE_DAYS)


_store = None
_store_lock = threading.Lock()


def get_store():
    global _store
    if _store is None:
        with _store_lock:
            if _store is None:
                if settings.mongo_uri:
                    _store = MongoStore(settings.mongo_uri, settings.mongo_db)
                else:
                    _store = JsonStore(DATA_DIR / "db.json")
                    log("db").info("using local JSON store app/data/db.json")
    return _store


def set_store(store):
    """Tests use this to plug in a temporary store."""
    global _store
    _store = store
