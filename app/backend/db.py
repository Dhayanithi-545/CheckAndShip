"""Storage for users and reports.

- If MONGO_URI is set (in .env), data goes to MongoDB (needs `pip install pymongo`).
- Otherwise it goes to a local JSON file: app/data/db.json. Good for development.

Both stores have the same five methods, so the rest of the app does not care which one is used.
Documents use our own string "id" field (not Mongo's _id).
"""
import json
import os
import threading
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


class JsonStore:
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        self.data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data), encoding="utf-8")
        tmp.replace(self.path)   # replace in one step, so a crash never leaves half a file

    @staticmethod
    def _match(doc, query):
        return all(doc.get(k) == v for k, v in query.items())

    def insert(self, collection, doc):
        with self.lock:
            self.data.setdefault(collection, []).append(doc)
            self._save()

    def find_one(self, collection, query):
        return next((dict(d) for d in self.data.get(collection, []) if self._match(d, query)), None)

    def find(self, collection, query, fields=None):
        """Newest first. `fields` limits which keys come back (to keep lists small)."""
        docs = [d for d in self.data.get(collection, []) if self._match(d, query)]
        docs.sort(key=lambda d: d.get("created", ""), reverse=True)
        return [{k: d.get(k) for k in fields} if fields else dict(d) for d in docs]

    def update(self, collection, query, changes):
        with self.lock:
            for d in self.data.get(collection, []):
                if self._match(d, query):
                    d.update(changes)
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
        self.db = MongoClient(uri)[db_name]
        self.db.users.create_index([("email", ASCENDING)], unique=True)
        self.db.reports.create_index([("user_id", ASCENDING), ("created", ASCENDING)])
        self.db.sessions.create_index([("id", ASCENDING)], unique=True)
        self.db.sessions.create_index([("user_id", ASCENDING)])

    def insert(self, collection, doc):
        self.db[collection].insert_one(dict(doc))   # copy: pymongo adds _id to the dict it gets

    def find_one(self, collection, query):
        return self.db[collection].find_one(query, {"_id": 0})

    def find(self, collection, query, fields=None):
        projection = {"_id": 0, **({f: 1 for f in fields} if fields else {})}
        return list(self.db[collection].find(query, projection).sort("created", -1))

    def update(self, collection, query, changes):
        self.db[collection].update_many(query, {"$set": changes})

    def delete(self, collection, query):
        return self.db[collection].delete_many(query).deleted_count


_store = None


def get_store():
    global _store
    if _store is None:
        uri = os.environ.get("MONGO_URI")
        _store = MongoStore(uri, os.environ.get("MONGO_DB", "checkandship")) if uri else JsonStore(DATA_DIR / "db.json")
    return _store
