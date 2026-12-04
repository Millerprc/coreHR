# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""BPMS-ACTIVATE-20261201: upgrade preserves values; downgrade fails before narrowing."""
import importlib.util
from pathlib import Path
from uuid import uuid4

import hris
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import BigInteger, Integer, inspect


@pytest.mark.asyncio
async def test_number_sequence_migration_preserves_values_and_guards_downgrade(test_engine, monkeypatch):
    path = Path(hris.__file__).resolve().parents[2] / "alembic/versions/f3a000000014_number_sequence_bigint.py"
    spec = importlib.util.spec_from_file_location("number_sequence_bigint_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    schema = "bpms_number_test_" + uuid4().hex
    async with test_engine.connect() as connection:
        transaction = await connection.begin()
        try:
            await connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
            await connection.exec_driver_sql(f'SET LOCAL search_path TO "{schema}"')
            await connection.exec_driver_sql("CREATE TABLE number_sequences (current_value INTEGER NOT NULL, max_value INTEGER NOT NULL)")
            await connection.exec_driver_sql("INSERT INTO number_sequences VALUES (999998, 999999)")

            def migrate(sync_connection, action):
                monkeypatch.setattr(migration, "op", Operations(MigrationContext.configure(sync_connection)))
                action()

            await connection.run_sync(migrate, migration.upgrade)
            columns = await connection.run_sync(lambda c: inspect(c).get_columns("number_sequences"))
            assert all(isinstance(column["type"], BigInteger) for column in columns)
            assert (await connection.exec_driver_sql("SELECT current_value, max_value FROM number_sequences")).one() == (999998, 999999)
            for column in ("current_value", "max_value"):
                await connection.exec_driver_sql(f"UPDATE number_sequences SET {column} = 9999999999")
                with pytest.raises(RuntimeError, match="32"):
                    await connection.run_sync(migrate, migration.downgrade)
                await connection.exec_driver_sql(f"UPDATE number_sequences SET {column} = 999999")
            await connection.run_sync(migrate, migration.downgrade)
            columns = await connection.run_sync(lambda c: inspect(c).get_columns("number_sequences"))
            assert all(isinstance(column["type"], Integer) and not isinstance(column["type"], BigInteger) for column in columns)
        finally:
            # DDL and all synthetic rows disappear together; public tables are never altered.
            await transaction.rollback()
