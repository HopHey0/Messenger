import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import OperationalError

from libs.messenger_common.repositories import PostgresRepository

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def postgres(monkeypatch, request):
    url_text = os.getenv("TEST_DATABASE_URL")
    if url_text:
        url = make_url(url_text).set(database="postgres")
    else:
        password = os.getenv("POSTGRES_PASSWORD") or dotenv_values(ROOT / ".env").get("POSTGRES_PASSWORD")
        if not password:
            pytest.skip("Не заданы TEST_DATABASE_URL или POSTGRES_PASSWORD тестового стека")
        url = URL.create("postgresql+psycopg", username="messenger", password=password,
                         host="127.0.0.1", port=55432, database="postgres",
                         query={"connect_timeout":"3"})
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    name = f"messenger_test_{uuid4().hex}"
    created = False
    try:
        try:
            with admin.connect() as conn:
                conn.execute(text(f'CREATE DATABASE "{name}"'))
                created = True
        except OperationalError as exc:
            if "refused" in str(exc).casefold() or "timeout" in str(exc).casefold():
                pytest.skip("Тестовая PostgreSQL недоступна")
            raise
        database_url = url.set(database=name).render_as_string(hide_password=False)
        monkeypatch.setenv("DATABASE_URL", database_url)
        cfg = Config()
        cfg.set_main_option("script_location", str(ROOT / "infra/postgres/alembic"))
        command.upgrade(cfg, "head")
        repo = PostgresRepository(database_url)
        try:
            yield repo
        finally:
            repo.engine.dispose()
    finally:
        if created:
            with admin.connect() as conn:
                conn.execute(text(f'DROP DATABASE "{name}"'))
        admin.dispose()


def check_repository(postgres, kind):
    with postgres.engine.connect() as conn:
        assert conn.scalar(text("SELECT version_num FROM alembic_version")) == "0001_records"
    with postgres.transaction() as tx:
        assert tx.get(kind, "id") is None
        tx.put(kind, "id", {"value":1})
    with postgres.transaction() as tx:
        assert tx.get(kind, "id") == {"value":1}
        tx.put(kind, "id", {"value":2})
    with pytest.raises(RuntimeError):
        with postgres.transaction() as tx:
            tx.put(kind, "id", {"value":3})
            raise RuntimeError("Rollback")
    with postgres.transaction() as tx:
        assert tx.list(kind) == [{"value":2}]
        tx.delete(kind, "id")
    with postgres.transaction() as tx:
        assert tx.get(kind, "id") is None
