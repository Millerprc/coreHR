# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""BPMS-ACTIVATE-20261201: real independent PostgreSQL connections, synthetic schema only."""
import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from hris.modules.bpms.models import BPMSSubmission
from hris.modules.bpms.schemas import BPMSDefinition
from hris.modules.bpms.service import BPMSService
from hris.modules.platform.models import UserAccount
from hris.modules.workflow.bpms_adapter import HRWorkflowRuntime
from hris.modules.workflow.models import WorkflowInstance, WorkflowTask, WorkflowTransition
from hris.shared.db.base import Base


@pytest.mark.asyncio
async def test_submit_and_decision_are_idempotent_across_connections(test_engine):
    pytest.importorskip("corehr_enterprise")
    # The integration fixture refuses non-test databases. A random schema isolates committed
    # concurrent transactions without touching existing data or disabling audit triggers.
    schema = "bpms_concurrency_test_" + uuid4().hex
    isolated = test_engine.execution_options(schema_translate_map={None: schema})
    async with test_engine.begin() as connection:
        await connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
    try:
        async with isolated.begin() as connection:
            # Clone migrated column types/indexes (metadata alone does not include every
            # historical type widening). Do not copy any existing row or audit trigger.
            for table in Base.metadata.sorted_tables:
                await connection.exec_driver_sql(
                    f'CREATE TABLE "{schema}"."{table.name}" (LIKE public."{table.name}" INCLUDING ALL)'
                )
        async with AsyncSession(isolated, expire_on_commit=False) as session, session.begin():
            actor = UserAccount(username="synthetic-concurrency", display_name="合成并发", password_hash="not-a-login-hash", status="active", failed_attempts=0)
            session.add(actor)
            await session.flush()
            actor_id = actor.id
            definition = BPMSDefinition.model_validate({
                "code": "CONCURRENCY", "name": "合成并发审批",
                "fields": [{"key": "reason", "label": "原因", "type": "text", "required": True}],
                "nodes": [{"id": "start", "label": "开始", "type": "start"}, {"id": "approval", "label": "审批", "type": "approval", "assignee_ids": [str(actor_id)]}, {"id": "end", "label": "结束", "type": "end"}],
                "edges": [{"source": "start", "target": "approval"}, {"source": "approval", "target": "end"}],
            })
            service = BPMSService(session, actor_id, HRWorkflowRuntime(session, actor_id, "concurrency-test"))
            version = await service.save(definition)
            await service.publish(version.id, version.revision)
            version_id = version.id

        key = uuid4()
        barrier = asyncio.Barrier(2)

        async def submit():
            async with AsyncSession(isolated, expire_on_commit=False) as session, session.begin():
                pid = await session.scalar(text("select pg_backend_pid()"))
                await barrier.wait()
                service = BPMSService(session, actor_id, HRWorkflowRuntime(session, actor_id, "concurrency-test"))
                row = await service.submit(version_id, {"reason": "合成"}, key)
                return row.id, pid

        async def pair(command):
            # Drain both transactions before schema cleanup, even if one request fails.
            results = await asyncio.wait_for(asyncio.gather(command(), command(), return_exceptions=True), timeout=30)
            for result in results:
                if isinstance(result, BaseException):
                    raise result
            return results

        first, second = await pair(submit)
        assert first[0] == second[0]
        assert first[1] != second[1]
        submission_id = first[0]
        async with AsyncSession(isolated) as session:
            assert await session.scalar(select(func.count()).select_from(BPMSSubmission)) == 1
            assert await session.scalar(select(func.count()).select_from(WorkflowInstance)) == 1
            assert await session.scalar(select(func.count()).select_from(WorkflowTask)) == 1
            task_id = await session.scalar(select(WorkflowTask.id))

        barrier = asyncio.Barrier(2)

        async def decide():
            async with AsyncSession(isolated, expire_on_commit=False) as session, session.begin():
                pid = await session.scalar(text("select pg_backend_pid()"))
                await barrier.wait()
                service = BPMSService(session, actor_id, HRWorkflowRuntime(session, actor_id, "concurrency-test"))
                result = await service.decide(submission_id, task_id, "approve", None, {})
                return result, pid

        first, second = await pair(decide)
        assert first[1] != second[1]
        assert first[0] == second[0]
        assert first[0]["status"] == "completed"
        async with AsyncSession(isolated) as session:
            assert await session.scalar(select(func.count()).select_from(WorkflowTransition).where(WorkflowTransition.action == "approve")) == 1
    finally:
        # Exact generated test-schema target only; no business schema or records are deleted.
        async with test_engine.begin() as connection:
            await connection.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
