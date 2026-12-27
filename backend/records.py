import json
import time
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine


class Records:
    def __init__(self, connection):
        self.execute = connection.exec_driver_sql

    def get(self, kind, name, default=None):
        row = self.execute(
            "SELECT value FROM records WHERE kind=? AND name=?", (kind, name)
        ).scalar()
        return json.loads(row) if row is not None else default

    def put(self, kind, name, data, expires=None):
        self.execute(
            "INSERT OR REPLACE INTO records(kind,name,value,expires) VALUES(?,?,?,?)",
            (kind, name, json.dumps(data, ensure_ascii=False), expires),
        )

    def all(self, kind):
        return {
            name: json.loads(value)
            for name, value in self.execute(
                "SELECT name,value FROM records WHERE kind=? ORDER BY rowid DESC", (kind,)
            )
        }

    def delete(self, kind, name):
        self.execute("DELETE FROM records WHERE kind=? AND name=?", (kind, name))


class RecordStore:
    """One short SQLite transaction per local change, never held across HTTP."""

    def __init__(self, path: Path):
        path.parent.mkdir(exist_ok=True, parents=True)
        self.path = path
        self.engine = create_engine(
            "sqlite:///" + self.path.as_posix(),
            connect_args={"timeout": 10, "check_same_thread": False},
        )
        with self.engine.begin() as connection:
            connection.exec_driver_sql("""CREATE TABLE IF NOT EXISTS records(
              kind TEXT NOT NULL, name TEXT NOT NULL, value TEXT NOT NULL, expires REAL,
              PRIMARY KEY(kind,name))""")
            if connection.exec_driver_sql("PRAGMA user_version").scalar() == 0:
                connection.exec_driver_sql("PRAGMA user_version=1")

    @contextmanager
    def transaction(self):
        with self.engine.connect() as connection:
            connection.exec_driver_sql("PRAGMA secure_delete=ON")
            connection.exec_driver_sql("BEGIN IMMEDIATE")
            connection.exec_driver_sql(
                "DELETE FROM records WHERE expires IS NOT NULL AND expires<=?", (time.time(),)
            )
            yield Records(connection)
            connection.commit()

    def get(self, kind, name, default=None):
        with self.transaction() as r:
            return r.get(kind, name, default)

    def close(self):
        self.engine.dispose()
