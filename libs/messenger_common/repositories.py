from contextlib import contextmanager
from copy import deepcopy
from threading import RLock
from typing import ContextManager, Protocol

from sqlalchemy import JSON, Column, MetaData, String, Table, create_engine, delete, select, text
from sqlalchemy.dialects.postgresql import insert

metadata = MetaData()
records = Table(
    "records", metadata,
    Column("kind", String, primary_key=True),
    Column("key", String, primary_key=True),
    Column("payload", JSON, nullable=False),
)


class Transaction(Protocol):
    def get(self, kind, key): ...
    def list(self, kind): ...
    def put(self, kind, key, payload): ...
    def delete(self, kind, key): ...


class Repository(Protocol):
    def transaction(self) -> ContextManager[Transaction]: ...


class MemoryRepository:
    def __init__(self):
        self.items = {}
        self.lock = RLock()

    @contextmanager
    def transaction(self):
        with self.lock:
            snapshot = deepcopy(self.items)
            yield MemoryTransaction(snapshot)
            self.items = snapshot


class MemoryTransaction:
    def __init__(self, items):
        self.items = items

    def get(self, kind, key):
        return deepcopy(self.items.get((kind, key)))

    def list(self, kind):
        return [deepcopy(value) for (category, _), value in self.items.items() if category == kind]

    def put(self, kind, key, payload):
        self.items[kind, key] = deepcopy(payload)

    def delete(self, kind, key):
        self.items.pop((kind, key), None)


class PostgresRepository:
    def __init__(self, url):
        self.engine = create_engine(url, pool_pre_ping=True)

    @contextmanager
    def transaction(self):
        with self.engine.begin() as conn:
            # One application instance per service. Serialize read-modify-write
            # transactions within this service database.
            conn.execute(text("SELECT pg_advisory_xact_lock(781781)"))
            yield PostgresTransaction(conn)


class PostgresTransaction:
    def __init__(self, conn):
        self.conn = conn

    def get(self, kind, key):
        return self.conn.scalar(select(records.c.payload).where(
            records.c.kind == kind, records.c.key == key,
        ))

    def list(self, kind):
        return list(self.conn.scalars(select(records.c.payload).where(records.c.kind == kind)))

    def put(self, kind, key, payload):
        self.conn.execute(insert(records).values(kind=kind, key=key, payload=payload)
                          .on_conflict_do_update(index_elements=["kind", "key"], set_={"payload": payload}))

    def delete(self, kind, key):
        self.conn.execute(delete(records).where(records.c.kind == kind, records.c.key == key))
