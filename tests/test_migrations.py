from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.sql.schema import MetaData

from app.models import Base
from tests.conftest import alembic_config, requires_db

pytestmark = requires_db

EXPECTED_TABLES = {
    "organizations",
    "users",
    "projects",
    "tasks",
    "audit_logs",
    "refresh_tokens",
    "alembic_version",
}


async def _table_names(url: str) -> set[str]:
    engine = create_async_engine(url)
    async with engine.connect() as conn:
        names = await conn.run_sync(lambda c: set(inspect(c).get_table_names()))
    await engine.dispose()
    return names


async def _schema_drift(url: str, metadata: MetaData) -> list[object]:
    engine = create_async_engine(url)
    async with engine.connect() as conn:

        def compare(sync_conn):  # type: ignore[no-untyped-def]
            ctx = MigrationContext.configure(sync_conn, opts={"compare_type": True})
            return compare_metadata(ctx, metadata)

        diff = await conn.run_sync(compare)
    await engine.dispose()
    return list(diff)


async def test_upgrade_creates_expected_tables(migrated_database: str) -> None:
    assert await _table_names(migrated_database) == EXPECTED_TABLES


async def test_models_and_migrations_are_in_sync(migrated_database: str) -> None:
    """Fails when someone changes a model without writing a migration."""
    assert await _schema_drift(migrated_database, Base.metadata) == []


def test_downgrade_then_upgrade_roundtrip(migrated_database: str) -> None:
    import asyncio

    cfg = alembic_config(migrated_database)
    try:
        command.downgrade(cfg, "base")
        assert asyncio.run(_table_names(migrated_database)) == {"alembic_version"}
    finally:
        command.upgrade(cfg, "head")
    assert asyncio.run(_table_names(migrated_database)) == EXPECTED_TABLES
