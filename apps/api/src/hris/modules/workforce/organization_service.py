# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from datetime import UTC, date, datetime, timedelta
import hashlib
import json
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from hris.core.config import get_settings
from hris.core.concurrency import VersionCommand
from hris.core.errors import ApiError
from hris.modules.workforce.hrg_partner_policy import assert_partner_types_exclusive
from hris.modules.workforce.legal_entity_service import lock_legal_entities, ensure_legal_entity_available
from hris.modules.platform.import_models import ImportBatchRow
from hris.modules.platform.governance_models import OutboxEvent
from hris.modules.platform.numbering import advance_number_sequence, next_number
from hris.modules.workforce.models import (
    AuditLog,
    CostCenter,
    LegalEntity,
    Organization,
    OrganizationCostAllocation,
    OrganizationLegalEntity,
    OrganizationType,
    OrganizationVersion,
    Person,
    RevenueTarget,
)
from hris.modules.workforce.organization_models import (
    BpServiceScope,
    OrganizationEvent,
    OrganizationLeader,
    OrganizationHrg,
    PersonBpMembership,
    RevenueTargetMonth,
)
from hris.modules.workforce.organization_policy import (
    DomainViolation,
    assert_allocation_total,
    assert_no_cycle,
    assert_revenue_total,
)
from hris.modules.workforce.organization_schemas import (
    BpMembershipCreate,
    BpMembershipView,
    BpServiceScopeSet,
    CostAllocationLine,
    CostAllocationSet,
    CostAllocationView,
    CostCenterCreate,
    CostCenterEdit,
    CostCenterView,
    OrganizationCreate,
    OrganizationEdit,
    OrganizationEventPage,
    OrganizationEventView,
    OrganizationLeaderSet,
    OrganizationSiblingOrder,
    OrganizationLegalEntitySet,
    OrganizationRelationsView,
    OrganizationTreeNode,
    OrganizationTypeCreate,
    OrganizationTypeUpdate,
    OrganizationTypeView,
    OrganizationVersionCreate,
    OrganizationView,
    RelationSetView,
    RevenueAggregationView,
    RevenueCurrencyTotal,
    RevenueTargetMonthInput,
    RevenueTargetSet,
    RevenueTargetView,
)


class OrganizationService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        actor_id: UUID,
        trace_id: str,
    ) -> None:
        self._session = session
        self._actor_id = actor_id
        self._trace_id = trace_id
        self._timezone = ZoneInfo(get_settings().business_timezone)
        self._hierarchy_locked = False
        self._hierarchy_versions: list[OrganizationVersion] | None = None
        self._hierarchy_events: list[OrganizationEvent] | None = None
        self._aggregate_versions: dict[UUID, int] = {}

    def business_date(self) -> date:
        return datetime.now(self._timezone).date()

    async def create_type(
        self,
        payload: OrganizationTypeCreate,
    ) -> OrganizationTypeView:
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:type_code))"),
            {"type_code": f"corehr:organization-type:{payload.code}"},
        )
        existing = await self._session.scalar(
            select(OrganizationType).where(OrganizationType.code == payload.code)
        )
        if existing is not None:
            raise ApiError(
                status_code=409,
                code="ORGANIZATION_TYPE_CODE_CONFLICT",
                message="组织类型代码已存在",
            )

        organization_type = OrganizationType(
            **payload.model_dump(),
            is_active=True,
        )
        self._session.add(organization_type)
        await self._session.flush()
        await self._audit(
            action="organization.type.create",
            object_type="organization_type",
            object_id=organization_type.id,
            reason="创建组织类型",
            before={},
            after=self._type_payload(organization_type),
        )
        await self._outbox(
            "organization.type.created",
            "organization_type",
            organization_type.id,
            {"organization_type_id": str(organization_type.id)},
        )
        return OrganizationTypeView.model_validate(organization_type)

    async def list_types(self, active_only: bool) -> list[OrganizationTypeView]:
        statement = select(OrganizationType)
        if active_only:
            statement = statement.where(OrganizationType.is_active.is_(True))
        items = (
            await self._session.scalars(
                statement.order_by(OrganizationType.sort_order, OrganizationType.code)
            )
        ).all()
        return [OrganizationTypeView.model_validate(item) for item in items]

    async def template_organization_options(self) -> dict[str, str]:
        # EXCEL-OPTIONS-20261201: use current effective organization events, without loading contacts.
        today = self.business_date()
        rows = (await self._session.execute(
            select(Organization.id, Organization.code, OrganizationVersion.name, OrganizationVersion.status)
            .join(OrganizationVersion, OrganizationVersion.organization_id == Organization.id)
            .where(OrganizationVersion.effective_from <= today,
                   or_(OrganizationVersion.effective_to.is_(None), OrganizationVersion.effective_to >= today))
            .order_by(Organization.code, OrganizationVersion.version)
        )).all()
        overlay = await self._tree_version_overlay(today)
        result: dict[str, str] = {}
        for identifier, code, name, status in rows:
            state = overlay.get(identifier)
            if (state["status"] if state else status) == "active":
                result[code] = state["name"] if state else name
            else:
                result.pop(code, None)
        return result

    async def update_type(
        self,
        type_id: UUID,
        payload: OrganizationTypeUpdate,
    ) -> OrganizationTypeView:
        # 2026-11-18：基础资料维护部门类型；停用与组织写入共用层级锁，防止检查后新增引用。
        await self.lock_hierarchy()
        organization_type = await self._session.get(OrganizationType, type_id)
        if organization_type is None:
            raise ApiError(
                status_code=404,
                code="ORGANIZATION_TYPE_NOT_FOUND",
                message="组织类型不存在",
            )
        # EDIT-UNUSED-20261126: renamed codes must not change identifiers displayed by historical versions.
        if payload.code is not None and payload.code != organization_type.code:
            await self._session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:type_code))"),
                {"type_code": f"corehr:organization-type:{payload.code}"})
            used = await self._session.scalar(select(OrganizationVersion.id).where(OrganizationVersion.organization_type_id == type_id).limit(1))
            planned = await self._session.scalar(select(OrganizationEvent.id).where(
                OrganizationEvent.status == "planned",
                OrganizationEvent.payload["organization_type_id"].as_string() == str(type_id),
            ).limit(1))
            imported = await self._session.scalar(select(ImportBatchRow.id).where(or_(
                ImportBatchRow.target_id == type_id,
                ImportBatchRow.payload["organization_type_code"].as_string() == organization_type.code,
            )).limit(1))
            if used is not None or planned is not None or imported is not None:
                raise ApiError(status_code=409, code="ORGANIZATION_TYPE_IN_USE", message="部门类型已被组织版本或导入引用，不能修改编号；可修改名称")
            duplicate = await self._session.scalar(select(OrganizationType.id).where(OrganizationType.code == payload.code, OrganizationType.id != type_id))
            if duplicate is not None:
                raise ApiError(status_code=409, code="ORGANIZATION_TYPE_CODE_EXISTS", message="部门类型编号已存在")
        if payload.is_active is False:
            referenced = await self._session.scalar(
                select(OrganizationVersion.id).where(
                    OrganizationVersion.organization_type_id == type_id,
                    OrganizationVersion.status == "active",
                    or_(OrganizationVersion.effective_to.is_(None), OrganizationVersion.effective_to >= self.business_date()),
                ).limit(1)
            )
            planned_reference = await self._session.scalar(
                select(OrganizationEvent.id).where(
                    OrganizationEvent.status == "planned",
                    OrganizationEvent.payload["organization_type_id"].as_string() == str(type_id),
                ).limit(1)
            )
            if referenced is not None or planned_reference is not None:
                raise ApiError(status_code=409, code="ORGANIZATION_TYPE_IN_USE", message="部门类型仍被当前或未来生效的组织引用，不能停用")
        before = self._type_payload(organization_type)
        changes = payload.model_dump(
            include={"code", "name", "sort_order", "is_active"},
            exclude_unset=True,
        )
        for field, value in changes.items():
            setattr(organization_type, field, value)
        await self._session.flush()
        await self._session.refresh(organization_type)
        await self._audit(
            action="organization.type.update",
            object_type="organization_type",
            object_id=organization_type.id,
            reason=payload.change_reason,
            before=before,
            after=self._type_payload(organization_type),
        )
        await self._outbox(
            "organization.type.updated",
            "organization_type",
            organization_type.id,
            {"organization_type_id": str(organization_type.id)},
        )
        return OrganizationTypeView.model_validate(organization_type)

    async def create(self, payload: OrganizationCreate, *, imported_code: str | None = None) -> OrganizationView:
        await self.lock_hierarchy()
        await self._lock_idempotency(payload.command.idempotency_key)
        existing_event = await self._event_by_idempotency(
            payload.command.idempotency_key
        )
        if existing_event is not None:
            if existing_event.event_type != "CREATE":
                self._raise_idempotency_conflict()
            return await self.get_as_of(
                existing_event.organization_id,
                existing_event.effective_date,
            )
        if payload.command.expected_version != 1:
            self._raise_version_conflict(1, payload.command.expected_version)

        await self._organization_type(payload.organization_type_id, active_required=True)
        if payload.parent_organization_id is not None:
            await self._require_active_parent(
                payload.parent_organization_id,
                payload.effective_from,
            )

        # ORG-IMPORT-20261118: explicit historical code is assigned before audit/outbox,
        # under the same hierarchy lock as ordinary creation; never rename after creation.
        if imported_code is not None:
            if not imported_code.strip() or len(imported_code) > 50:
                raise ApiError(status_code=422, code="ORGANIZATION_CODE_INVALID", message="组织编号须为1至50字符")
            if await self._session.scalar(select(Organization.id).where(Organization.code == imported_code)):
                raise ApiError(status_code=409, code="ORGANIZATION_CODE_EXISTS", message="组织编号已存在")
            code = imported_code
            if len(code) == 6 and code.isascii() and code.isdigit():
                await advance_number_sequence(self._session, sequence_code="ORG_NUMBER", width=6,
                                              max_value=999_999, minimum_value=int(code))
        else:
            code = await next_number(self._session, sequence_code="ORG_NUMBER", width=6, max_value=999_999)
        organization = Organization(code=code)
        self._session.add(organization)
        await self._session.flush()

        parents = await self._parent_map_as_of(payload.effective_from)
        try:
            assert_no_cycle(
                organization.id,
                payload.parent_organization_id,
                parents,
            )
        except DomainViolation as exc:
            self._raise_domain(exc)

        version = OrganizationVersion(
            organization_id=organization.id,
            version=1,
            name=payload.name,
            organization_type_id=payload.organization_type_id,
            parent_organization_id=payload.parent_organization_id,
            country_code=payload.country_code,
            status="active",
            effective_from=payload.effective_from,
            effective_to=payload.effective_to,
            is_current=payload.effective_from <= self.business_date()
            and (payload.effective_to is None or payload.effective_to >= self.business_date()),
            change_reason=payload.command.change_reason,
        )
        self._session.add(version)
        await self._session.flush()
        if self._hierarchy_versions is not None:
            self._hierarchy_versions.append(version)

        event = OrganizationEvent(
            organization_id=organization.id,
            event_type="CREATE",
            effective_date=payload.effective_from,
            status="applied",
            payload={"organization_id": str(organization.id), "version": 1},
            expected_version=1,
            idempotency_key=payload.command.idempotency_key,
            change_reason=payload.command.change_reason,
            applied_at=datetime.now(UTC),
        )
        self._session.add(event)
        await self._session.flush()
        await self._audit(
            action="organization.create",
            object_type="organization",
            object_id=organization.id,
            reason=payload.command.change_reason,
            before={},
            after=self._version_payload(version, code),
        )
        await self._outbox(
            "organization.created",
            "organization",
            organization.id,
            {"organization_id": str(organization.id), "version": 1},
        )
        await self._write_inline_relations(organization.id, payload.model_dump(), payload.effective_from, payload.command.change_reason)
        return await self.get_as_of(organization.id, payload.effective_from)


    async def reorder_siblings(self, payload: OrganizationSiblingOrder) -> list[OrganizationTreeNode]:
        # ORG-SORT-20261119: display-only order, immediate and shared, without changing hierarchy.
        await self.lock_hierarchy()
        tree = await self.get_current_tree()
        def find(nodes: list[OrganizationTreeNode]) -> OrganizationTreeNode | None:
            for node in nodes:
                if node.id == payload.parent_organization_id:
                    return node
                found = find(node.children)
                if found:
                    return found
            return None
        parent = find(tree)
        requested = payload.organization_ids
        if parent is None:
            raise ApiError(status_code=422, code="ORGANIZATION_PARENT_NOT_ACTIVE", message="上级部门当前不存在或未启用")
        before = [node.id for node in parent.children]
        if len(set(requested)) != len(requested) or set(before) != set(requested):
            raise ApiError(status_code=409, code="ORGANIZATION_SIBLINGS_CHANGED", message="同级部门已变化或排序包含非同级部门，请刷新后重试")
        rows = (await self._session.scalars(select(Organization).where(Organization.id.in_(requested)))).all()
        positions = {organization_id: position for position, organization_id in enumerate(requested)}
        for row in rows:
            row.sort_order = positions[row.id]
        await self._session.flush()
        await self._audit(action="organization.siblings.reorder", object_type="organization", object_id=parent.id,
                          reason="拖动排序（系统记录）", before={"organization_ids": [str(value) for value in before]},
                          after={"organization_ids": [str(value) for value in requested]})
        return await self.get_current_tree()

    async def _edit_token(self, organization_id: UUID) -> str:
        """2026-11-18：业务version不因纠错增加，独立快照令牌防止覆盖并发修正及关联修改。"""
        state = []
        for model in (OrganizationVersion, OrganizationEvent, OrganizationLegalEntity, OrganizationLeader, OrganizationHrg):
            rows = (await self._session.scalars(select(model).where(model.organization_id == organization_id).order_by(model.id))).all()
            state.append([{column.name: getattr(row, column.name) for column in model.__table__.columns} for row in rows])
        return hashlib.sha256(json.dumps(state, sort_keys=True, default=str).encode()).hexdigest()

    async def _check_edit(self, organization_id: UUID, payload: OrganizationEdit) -> None:
        await self._lock_organization(organization_id)
        aggregate = await self._aggregate_version(organization_id)
        self._assert_expected_version(aggregate, payload.command)
        if payload.edit_token != await self._edit_token(organization_id):
            raise ApiError(status_code=409, code="ORGANIZATION_EDIT_CONFLICT", message="组织内容已被修改，请刷新后重试")

    async def _validate_inline_relations(self, payload: dict[str, Any], effective_date: date, *, organization_id: UUID | None = None, existing_legal_ids: list[str] | None = None) -> None:
        await lock_legal_entities(self._session)
        preserved = set(existing_legal_ids or [])
        if organization_id is not None:
            preserved.update(str(value) for value in await self._session.scalars(select(OrganizationLegalEntity.legal_entity_id).where(
                OrganizationLegalEntity.organization_id == organization_id,
                OrganizationLegalEntity.effective_from <= effective_date,
                or_(OrganizationLegalEntity.effective_to.is_(None), OrganizationLegalEntity.effective_to >= effective_date))))
        for key, model in (("legal_entity_ids", LegalEntity), ("leader_person_ids", Person), ("hrg_person_ids", Person)):
            ids = payload.get(key)
            if ids is None:
                continue
            if len(set(ids)) != len(ids) or (key in {"leader_person_ids", "hrg_person_ids"} and len(ids) > 3):
                raise ApiError(status_code=422, code="ORGANIZATION_RELATION_INVALID", message="关联不能重复，负责人及HRG各最多三人")
            for raw_id in ids:
                if model is LegalEntity:
                    if str(raw_id) not in preserved:
                        await ensure_legal_entity_available(self._session, UUID(str(raw_id)), effective_date)
                    continue
                row = await self._session.get(model, UUID(str(raw_id)))
                if row is None or row.status != "active":
                    raise ApiError(status_code=422, code="ORGANIZATION_RELATION_INVALID", message="关联对象不存在或未启用")

    async def _write_inline_relations(self, organization_id: UUID, data: dict[str, Any], effective_date: date, reason: str) -> None:
        # 2026-11-18：一次保存同事务；纠错关联从今天起形成快照，不改写过去期间。
        await self._validate_inline_relations(data, effective_date, organization_id=organization_id)
        for key, model, foreign_key, kind in (
            ("legal_entity_ids", OrganizationLegalEntity, "legal_entity_id", "LEGAL_ENTITY_SET"),
            ("leader_person_ids", OrganizationLeader, "person_id", "LEADER_SET"),
            ("hrg_person_ids", OrganizationHrg, "person_id", "HRG_SET"),
        ):
            if data.get(key) is None:
                continue
            ids = [UUID(str(value)) for value in data[key]]
            rows = list((await self._session.scalars(select(model).where(model.organization_id == organization_id))).all())
            current = [row for row in rows if row.effective_from <= effective_date and (row.effective_to is None or row.effective_to >= effective_date)]
            if set(ids) == {getattr(row, foreign_key) for row in current}:
                continue
            # 不覆盖独立维护的未来关系；要求先处理冲突，再执行整组写入。
            if any(row.effective_from > effective_date for row in rows):
                raise ApiError(status_code=409, code="ORGANIZATION_RELATION_FUTURE_CONFLICT", message="已有后续关联版本，请先处理后续关联再保存")
            before = [str(getattr(row, foreign_key)) for row in current]
            for row in current:
                if row.effective_from == effective_date:
                    await self._session.delete(row)
                else:
                    row.effective_to = effective_date - timedelta(days=1)
                    if model is OrganizationLegalEntity:
                        row.is_current = False
            await self._session.flush()
            old_version = await self._relation_version(organization_id, kind)
            next_version = old_version + 1
            self._session.add_all([model(organization_id=organization_id, **{foreign_key: related_id}, effective_from=effective_date, effective_to=None, version=next_version) for related_id in ids])
            await self._session.flush()
            await self._record_relation_event(organization_id=organization_id, event_type=kind, effective_date=effective_date, command=VersionCommand(expected_version=old_version, idempotency_key=uuid4(), change_reason=reason), version=next_version, related_ids=ids)
            await self._audit(action="organization.relation.correct", object_type="organization", object_id=organization_id, reason=reason, before={key: before}, after={key: [str(value) for value in ids]})

        # ORG-HRG-UNIFIED-20261201: inline edits/create/application share one guard.
        await assert_partner_types_exclusive(self._session)

    async def _validate_remaining_plans(self, organization_id: UUID) -> None:
        self._hierarchy_versions = None
        self._hierarchy_events = None
        events = (await self._session.scalars(select(OrganizationEvent).where(OrganizationEvent.event_type == "VERSION_CHANGE", OrganizationEvent.status == "planned").order_by(OrganizationEvent.effective_date))).all()
        for event in events:
            parent = event.payload.get("parent_organization_id")
            await self._validate_version_target(event.organization_id, UUID(parent) if parent else None, UUID(event.payload["organization_type_id"]), event.effective_date)

    async def correct_current(self, organization_id: UUID, payload: OrganizationEdit) -> OrganizationView:
        await self.lock_hierarchy()
        await self._check_edit(organization_id, payload)
        today = self.business_date()
        actual = await self._latest_actual_version(organization_id)
        state = await self._state_as_of(organization_id, today)
        if actual.version != payload.target_version or state["version"] != actual.version or actual.effective_from > today or (actual.effective_to is not None and actual.effective_to < today):
            raise ApiError(status_code=409, code="ORGANIZATION_VERSION_NOT_EDITABLE", message="只允许纠正当前生效版本")
        await self._validate_version_target(organization_id, payload.parent_organization_id, payload.organization_type_id, today, current_organization_type_id=actual.organization_type_id)
        await self._validate_inline_relations(payload.model_dump(), today, organization_id=organization_id)
        before = self._version_payload(actual, None)
        changes = payload.model_dump(include={"name", "organization_type_id", "parent_organization_id", "country_code"})
        for key, value in changes.items():
            setattr(actual, key, value)
        actual.updated_at = datetime.now(UTC)
        await self._session.flush()
        await self._validate_remaining_plans(organization_id)
        await self._write_inline_relations(organization_id, payload.model_dump(), today, payload.command.change_reason)
        await self._audit(action="organization.version.correct", object_type="organization", object_id=organization_id, reason=payload.command.change_reason, before=before, after=self._version_payload(actual, None))
        await self._outbox("organization.version.corrected", "organization", organization_id, {"organization_id": str(organization_id), "version": actual.version})
        return await self.get_as_of(organization_id, today)

    async def edit_planned(self, event_id: UUID, payload: OrganizationEdit) -> OrganizationEventView:
        await self.lock_hierarchy()
        event = await self._session.get(OrganizationEvent, event_id, populate_existing=True)
        if event is None:
            raise ApiError(status_code=404, code="ORGANIZATION_EVENT_NOT_FOUND", message="组织事件不存在")
        await self._check_edit(event.organization_id, payload)
        if event.event_type != "VERSION_CHANGE" or event.status != "planned" or event.effective_date <= self.business_date() or payload.target_version != event.expected_version + 1:
            raise ApiError(status_code=409, code="ORGANIZATION_VERSION_NOT_EDITABLE", message="只允许编辑未来待生效版本")
        await self._validate_version_target(event.organization_id, payload.parent_organization_id, payload.organization_type_id, event.effective_date)
        await self._validate_inline_relations(payload.model_dump(), event.effective_date, organization_id=event.organization_id, existing_legal_ids=event.payload.get("legal_entity_ids"))
        before = dict(event.payload)
        data = payload.model_dump(mode="json", include={"name", "organization_type_id", "parent_organization_id", "country_code", "legal_entity_ids", "leader_person_ids", "hrg_person_ids"}, exclude_none=False)
        # ORG-HRG-20261119: omitted/None relations preserve the plan; [] explicitly clears it.
        # Keep None for scalar fields (parent/country), where it retains its clearing meaning.
        for key in ("legal_entity_ids", "leader_person_ids", "hrg_person_ids"):
            if data.get(key) is None:
                data.pop(key, None)
        event.payload = {**event.payload, **data}
        event.updated_at = datetime.now(UTC)
        await self._session.flush()
        await self._validate_remaining_plans(event.organization_id)
        await assert_partner_types_exclusive(self._session)
        await self._audit(action="organization.version.edit_planned", object_type="organization_event", object_id=event.id, reason=payload.command.change_reason, before=before, after=event.payload)
        await self._outbox("organization.version.edited", "organization", event.organization_id, {"event_id": str(event.id)})
        return OrganizationEventView.model_validate(event)

    async def schedule_version(
        self,
        organization_id: UUID,
        payload: OrganizationVersionCreate,
    ) -> OrganizationEventView:
        await self.lock_hierarchy()
        await self._lock_idempotency(payload.command.idempotency_key)
        event_payload = {
            "name": payload.name,
            "organization_type_id": str(payload.organization_type_id),
            "parent_organization_id": (
                str(payload.parent_organization_id)
                if payload.parent_organization_id
                else None
            ),
            "country_code": payload.country_code,
            "status": payload.status,
        }
        for key in ("legal_entity_ids", "leader_person_ids", "hrg_person_ids"):
            if getattr(payload, key) is not None:
                event_payload[key] = [str(value) for value in getattr(payload, key)]
        await self._validate_inline_relations(event_payload, payload.effective_date, organization_id=organization_id)
        existing_event = await self._event_by_idempotency(
            payload.command.idempotency_key
        )
        if existing_event is not None:
            if (
                existing_event.event_type != "VERSION_CHANGE"
                or existing_event.organization_id != organization_id
                or existing_event.effective_date != payload.effective_date
                or existing_event.payload != event_payload
                or existing_event.expected_version != payload.command.expected_version
                or existing_event.change_reason != payload.command.change_reason
                or existing_event.status not in {"planned", "applied", "cancelled"}
            ):
                self._raise_idempotency_conflict()
            return OrganizationEventView.model_validate(existing_event)

        await self._lock_organization(organization_id)
        await self._organization(organization_id)
        aggregate_version = await self._aggregate_version(organization_id)
        if payload.command.expected_version != aggregate_version:
            self._raise_version_conflict(
                aggregate_version,
                payload.command.expected_version,
            )

        # ORG-DRAG-20261118: corrections do not increment aggregate versions; check the
        # snapshot under the same lock before accepting a dragged department's new parent.
        if payload.edit_token is not None and payload.edit_token != await self._edit_token(organization_id):
            raise ApiError(status_code=409, code="ORGANIZATION_EDIT_CONFLICT", message="组织内容已被修改，请刷新后重新确认变更")

        latest_actual = await self._latest_actual_version(organization_id)
        if payload.effective_date <= latest_actual.effective_from:
            raise ApiError(
                status_code=422,
                code="EFFECTIVE_DATE_INVALID",
                message="新版本生效日期必须晚于当前版本起始日期",
            )
        latest_planned = await self._session.scalar(
            select(OrganizationEvent)
            .where(
                OrganizationEvent.organization_id == organization_id,
                OrganizationEvent.event_type == "VERSION_CHANGE",
                OrganizationEvent.status == "planned",
            )
            .order_by(OrganizationEvent.effective_date.desc())
            .limit(1)
        )
        if latest_planned is not None and payload.effective_date <= latest_planned.effective_date:
            raise ApiError(
                status_code=422,
                code="EFFECTIVE_DATE_SEQUENCE_INVALID",
                message="后续计划版本的生效日期必须晚于已有计划版本",
            )

        current_state = await self._state_as_of(organization_id, payload.effective_date)
        # Requirement: D-109 — 排期与生效共用同一套目标校验
        # （组织类型启用 / 上级有效 / 上下级无环路）。
        await self._validate_version_target(
            organization_id,
            payload.parent_organization_id,
            payload.organization_type_id,
            payload.effective_date,
            current_organization_type_id=current_state["organization_type_id"],
        )

        event = OrganizationEvent(
            organization_id=organization_id,
            event_type="VERSION_CHANGE",
            effective_date=payload.effective_date,
            status="planned",
            payload=event_payload,
            expected_version=payload.command.expected_version,
            idempotency_key=payload.command.idempotency_key,
            change_reason=payload.command.change_reason,
        )
        self._session.add(event)
        await self._session.flush()
        self._aggregate_versions[organization_id] = aggregate_version + 1
        await assert_partner_types_exclusive(self._session)
        if self._hierarchy_events is not None:
            self._hierarchy_events.append(event)
        await self._audit(
            action="organization.version.schedule",
            object_type="organization_event",
            object_id=event.id,
            reason=payload.command.change_reason,
            before={"version": aggregate_version},
            after={
                "organization_id": str(organization_id),
                "effective_date": payload.effective_date.isoformat(),
                "planned_version": aggregate_version + 1,
            },
        )
        await self._outbox(
            "organization.version.scheduled",
            "organization",
            organization_id,
            {
                "organization_id": str(organization_id),
                "event_id": str(event.id),
                "expected_version": aggregate_version,
            },
        )
        if payload.effective_date <= self.business_date():
            await self._apply_event(event)
        return OrganizationEventView.model_validate(event)

    async def cancel_event(
        self,
        event_id: UUID,
        command: VersionCommand,
    ) -> OrganizationEventView:
        await self.lock_hierarchy()
        event = await self._session.get(OrganizationEvent, event_id, populate_existing=True)
        if event is None:
            raise ApiError(
                status_code=404,
                code="ORGANIZATION_EVENT_NOT_FOUND",
                message="组织计划事件不存在",
            )
        if event.status == "cancelled":
            return OrganizationEventView.model_validate(event)
        if event.status != "planned" or event.effective_date <= self.business_date():
            raise ApiError(
                status_code=409,
                code="ORGANIZATION_EVENT_NOT_CANCELLABLE",
                message="只有待生效事件可以取消",
            )

        await self.lock_hierarchy()
        await self._lock_organization(event.organization_id)
        aggregate_version = await self._aggregate_version(event.organization_id)
        if command.expected_version != aggregate_version:
            self._raise_version_conflict(aggregate_version, command.expected_version)
        latest = await self._session.scalar(
            select(OrganizationEvent)
            .where(
                OrganizationEvent.organization_id == event.organization_id,
                OrganizationEvent.status == "planned",
                OrganizationEvent.event_type == "VERSION_CHANGE",
            )
            .order_by(OrganizationEvent.expected_version.desc())
            .limit(1)
        )
        if latest is None or latest.id != event.id:
            raise ApiError(
                status_code=409,
                code="ORGANIZATION_EVENT_DEPENDENCY_EXISTS",
                message="该事件之后仍有计划版本，请先取消最后一个计划版本",
            )

        event.status = "cancelled"
        event.cancelled_at = datetime.now(UTC)
        await self._session.flush()
        # ORG-HRG-UNIFIED-20261201: undoing a future clear can restore a conflict.
        await assert_partner_types_exclusive(self._session)
        await self._session.refresh(event)
        await self._audit(
            action="organization.version.cancel",
            object_type="organization_event",
            object_id=event.id,
            reason=command.change_reason,
            before={"status": "planned"},
            after={"status": "cancelled"},
        )
        await self._outbox(
            "organization.version.cancelled",
            "organization",
            event.organization_id,
            {
                "organization_id": str(event.organization_id),
                "event_id": str(event.id),
            },
        )
        return OrganizationEventView.model_validate(event)

    async def apply_due_events(self, business_date: date) -> int:
        await self.lock_hierarchy()
        events = list(
            (
                await self._session.scalars(
                    select(OrganizationEvent)
                    .where(
                        OrganizationEvent.event_type == "VERSION_CHANGE",
                        OrganizationEvent.status == "planned",
                        OrganizationEvent.effective_date <= business_date,
                    )
                    .order_by(
                        OrganizationEvent.effective_date,
                        OrganizationEvent.expected_version,
                        OrganizationEvent.created_at,
                    )
                )
            ).all()
        )
        for event in events:
            await self._lock_organization(event.organization_id)
            await self._apply_event(event)
        return len(events)

    async def get_current_tree(
        self,
        effective_at: date | None = None,
    ) -> list[OrganizationTreeNode]:
        # Requirement: D-103 — 组织树按生效日期渲染时点结构：
        # 不传 effective_at 时沿用当前业务日，响应结构与既有调用方完全一致；
        # Requirement: D-013 — 只允许查看当前与历史时点，未来时点由接口层拒绝。
        as_of = effective_at or self.business_date()
        rows = (
            await self._session.execute(
                select(Organization, OrganizationVersion, OrganizationType)
                .join(
                    OrganizationVersion,
                    OrganizationVersion.organization_id == Organization.id,
                )
                .join(
                    OrganizationType,
                    OrganizationType.id == OrganizationVersion.organization_type_id,
                )
                .where(
                    OrganizationVersion.effective_from <= as_of,
                    or_(
                        OrganizationVersion.effective_to.is_(None),
                        OrganizationVersion.effective_to >= as_of,
                    ),
                    OrganizationVersion.status == "active",
                )
                .order_by(OrganizationType.sort_order, Organization.code)
            )
        ).all()

        # Requirement: D-103 — 生效事件口径：生效日期 ≤ as_of 的组织版本变更事件，
        # 在该时点即视为已生效，叠加在版本区间结果之上；
        # 与 _state_as_of / _parent_map_as_of 的时点口径保持一致。
        overlay = await self._tree_version_overlay(as_of)
        overlay_types = await self._organization_types_by_id(
            {state["organization_type_id"] for state in overlay.values()}
        )

        nodes: dict[UUID, OrganizationTreeNode] = {}
        parents: dict[UUID, UUID | None] = {}
        order: dict[UUID, tuple[int, int, str]] = {}
        for organization, version, organization_type in rows:
            state = overlay.get(organization.id)
            if state is None:
                name = version.name
                status = version.status
                parent_organization_id = version.parent_organization_id
            else:
                name = state["name"]
                status = state["status"]
                parent_organization_id = state["parent_organization_id"]
                organization_type = overlay_types.get(
                    state["organization_type_id"],
                    organization_type,
                )
            if status != "active":
                # 该时点已停用的组织不进入组织树，与版本区间的有效状态口径一致。
                continue
            nodes[organization.id] = OrganizationTreeNode(
                id=organization.id,
                code=organization.code,
                name=name,
                organization_type_code=organization_type.code,
                status=status,
            )
            parents[organization.id] = parent_organization_id
            order[organization.id] = (organization.sort_order, organization_type.sort_order, organization.code)

        await self._populate_tree_contacts(nodes, as_of)
        roots: list[OrganizationTreeNode] = []
        try:
            for organization_id, parent_id in parents.items():
                assert_no_cycle(organization_id, parent_id, parents)
        except DomainViolation as exc:
            raise ApiError(
                status_code=409,
                code="ORGANIZATION_TREE_INVALID",
                message=exc.message,
            ) from exc
        for organization_id, node in nodes.items():
            parent_id = parents[organization_id]
            if parent_id is None or parent_id not in nodes:
                roots.append(node)
            else:
                nodes[parent_id].children.append(node)

        def sort_tree(items: list[OrganizationTreeNode]) -> None:
            items.sort(key=lambda item: order[item.id])
            for item in items:
                sort_tree(item.children)

        sort_tree(roots)
        reachable: set[UUID] = set()

        def collect(items: list[OrganizationTreeNode]) -> None:
            for item in items:
                if item.id in reachable:
                    continue
                reachable.add(item.id)
                collect(item.children)

        collect(roots)
        if len(reachable) != len(nodes):
            raise ApiError(
                status_code=409,
                code="ORGANIZATION_TREE_INVALID",
                message="当前组织树存在循环或不可达节点",
            )
        return roots

    async def _populate_tree_contacts(
        self, nodes: dict[UUID, OrganizationTreeNode], as_of: date,
    ) -> None:
        # ORG-HRG-UNIFIED-20261201: human-resource partners use canonical HRG. Batch names from
        # independent HRG/leader relations, never BP scopes or sensitive archives.
        if not nodes:
            return
        organization_ids = list(nodes)
        leaders: dict[UUID, list[UUID]] = {key: [] for key in nodes}
        rows = (await self._session.execute(select(
            OrganizationLeader.organization_id, OrganizationLeader.person_id,
        ).where(
            OrganizationLeader.organization_id.in_(organization_ids),
            OrganizationLeader.effective_from <= as_of,
            or_(OrganizationLeader.effective_to.is_(None), OrganizationLeader.effective_to >= as_of),
        ).order_by(OrganizationLeader.person_id))).all()
        for organization_id, person_id in rows:
            leaders[organization_id].append(person_id)
        hrgs: dict[UUID, list[UUID]] = {key: [] for key in nodes}
        hrg_rows = (await self._session.execute(select(
            OrganizationHrg.organization_id, OrganizationHrg.person_id,
        ).where(
            OrganizationHrg.organization_id.in_(organization_ids),
            OrganizationHrg.effective_from <= as_of,
            or_(OrganizationHrg.effective_to.is_(None), OrganizationHrg.effective_to >= as_of),
        ).order_by(OrganizationHrg.person_id))).all()
        for organization_id, person_id in hrg_rows:
            hrgs[organization_id].append(person_id)
        # Due but unapplied plans must agree with the detail's relation projection;
        # an explicit empty list clears leaders, while omitted values retain them.
        plans = (await self._session.scalars(select(OrganizationEvent).where(
            OrganizationEvent.organization_id.in_(organization_ids),
            OrganizationEvent.event_type == "VERSION_CHANGE",
            OrganizationEvent.status == "planned",
            OrganizationEvent.effective_date <= as_of,
        ).order_by(OrganizationEvent.effective_date, OrganizationEvent.expected_version))).all()
        for event in plans:
            if event.payload.get("leader_person_ids") is not None:
                leaders[event.organization_id] = [UUID(value) for value in event.payload["leader_person_ids"]]
            if event.payload.get("hrg_person_ids") is not None:
                hrgs[event.organization_id] = [UUID(value) for value in event.payload["hrg_person_ids"]]
        person_ids = {person_id for group in (leaders, hrgs) for ids in group.values() for person_id in ids}
        names = dict((await self._session.execute(select(Person.id, Person.display_name).where(
            Person.id.in_(person_ids),
        ))).all()) if person_ids else {}
        for organization_id, node in nodes.items():
            node.leader_names = [names[person_id] for person_id in dict.fromkeys(leaders[organization_id]) if person_id in names]
            node.hrg_names = [names[person_id] for person_id in dict.fromkeys(hrgs[organization_id]) if person_id in names]

    async def _tree_version_overlay(
        self,
        as_of: date,
    ) -> dict[UUID, dict[str, Any]]:
        # Requirement: D-103 — 生效事件口径：生效日期 ≤ as_of 的版本变更事件在该时点已生效，
        # 即使尚未落成组织版本行，也要叠加到时点组织树上。
        events = (
            await self._session.scalars(
                select(OrganizationEvent)
                .where(
                    OrganizationEvent.event_type == "VERSION_CHANGE",
                    OrganizationEvent.status == "planned",
                    OrganizationEvent.effective_date <= as_of,
                )
                .order_by(
                    OrganizationEvent.effective_date,
                    OrganizationEvent.expected_version,
                )
            )
        ).all()
        overlay: dict[UUID, dict[str, Any]] = {}
        for event in events:
            payload = event.payload
            organization_type_id = payload.get("organization_type_id")
            name = payload.get("name")
            if not organization_type_id or not name:
                continue
            parent_organization_id = payload.get("parent_organization_id")
            overlay[event.organization_id] = {
                "name": name,
                "organization_type_id": UUID(organization_type_id),
                "parent_organization_id": (
                    UUID(parent_organization_id) if parent_organization_id else None
                ),
                "status": payload.get("status", "active"),
            }
        return overlay

    async def _organization_types_by_id(
        self,
        type_ids: set[UUID],
    ) -> dict[UUID, OrganizationType]:
        if not type_ids:
            return {}
        rows = (
            await self._session.scalars(
                select(OrganizationType).where(OrganizationType.id.in_(type_ids))
            )
        ).all()
        return {row.id: row for row in rows}

    async def get_as_of(
        self,
        organization_id: UUID,
        effective_at: date,
    ) -> OrganizationView:
        organization = await self._organization(organization_id)
        state = await self._state_as_of(organization_id, effective_at)
        organization_type = await self._organization_type(
            state["organization_type_id"],
            active_required=False,
        )
        parent_code: str | None = None
        if state["parent_organization_id"] is not None:
            parent = await self._organization(state["parent_organization_id"])
            parent_code = parent.code
        planned_events = list(
            (
                await self._session.scalars(
                    select(OrganizationEvent)
                    .where(
                        OrganizationEvent.organization_id == organization_id,
                        OrganizationEvent.event_type == "VERSION_CHANGE",
                        OrganizationEvent.status == "planned",
                    )
                    .order_by(OrganizationEvent.effective_date)
                )
            ).all()
        )
        return OrganizationView(
            edit_token=await self._edit_token(organization_id),
            aggregate_version=await self._aggregate_version(organization_id),
            id=organization.id,
            code=organization.code,
            name=state["name"],
            organization_type_id=organization_type.id,
            organization_type_code=organization_type.code,
            organization_type_name=organization_type.name,
            parent_organization_id=state["parent_organization_id"],
            parent_organization_code=parent_code,
            country_code=state["country_code"],
            status=state["status"],
            effective_from=state["effective_from"],
            effective_to=state["effective_to"],
            version=state["version"],
            planned_events=[
                OrganizationEventView.model_validate(event) for event in planned_events
            ],
        )

    async def list_change_events(
        self,
        organization_id: UUID,
        *,
        limit: int,
        offset: int,
    ) -> OrganizationEventPage:
        # Requirement: ORG-PROT-002 — 详情页变更记录只汇总组织创建与版本变更，
        # 不混入法人、负责人、BP和财务维度事件。
        await self._organization(organization_id)
        filters = (
            OrganizationEvent.organization_id == organization_id,
            OrganizationEvent.event_type.in_(["CREATE", "VERSION_CHANGE"]),
        )
        total = int(
            await self._session.scalar(
                select(func.count()).select_from(OrganizationEvent).where(*filters)
            )
            or 0
        )
        events = list(
            (
                await self._session.scalars(
                    select(OrganizationEvent)
                    .where(*filters)
                    .order_by(
                        OrganizationEvent.effective_date.desc(),
                        OrganizationEvent.created_at.desc(),
                    )
                    .limit(limit)
                    .offset(offset)
                )
            ).all()
        )
        return OrganizationEventPage(
            items=[OrganizationEventView.model_validate(event) for event in events],
            total=total,
            limit=limit,
            offset=offset,
        )

    async def set_legal_entities(
        self,
        organization_id: UUID,
        payload: OrganizationLegalEntitySet,
    ) -> RelationSetView:
        await self._lock_idempotency(payload.command.idempotency_key)
        existing_event = await self._event_by_idempotency(
            payload.command.idempotency_key
        )
        if existing_event is not None:
            return self._relation_set_from_event(
                existing_event,
                expected_type="LEGAL_ENTITY_SET",
            )

        await self._lock_organization(organization_id)
        await self._organization(organization_id)
        related_ids = self._unique_ids(
            payload.legal_entity_ids,
            code="LEGAL_ENTITY_DUPLICATE",
            message="法人主体不能重复",
        )
        await lock_legal_entities(self._session)
        preserved = set(await self._session.scalars(select(OrganizationLegalEntity.legal_entity_id).where(
            OrganizationLegalEntity.organization_id == organization_id,
            OrganizationLegalEntity.effective_from <= payload.effective_from,
            or_(OrganizationLegalEntity.effective_to.is_(None), OrganizationLegalEntity.effective_to >= payload.effective_from))))
        for legal_entity_id in related_ids:
            if legal_entity_id not in preserved:
                await ensure_legal_entity_available(self._session, legal_entity_id, payload.effective_from)

        current_version = await self._relation_version(
            organization_id,
            "LEGAL_ENTITY_SET",
        )
        self._assert_expected_version(current_version, payload.command)
        prior_rows = list(
            (
                await self._session.scalars(
                    select(OrganizationLegalEntity).where(
                        OrganizationLegalEntity.organization_id == organization_id,
                        or_(
                            OrganizationLegalEntity.effective_to.is_(None),
                            OrganizationLegalEntity.effective_to >= payload.effective_from,
                        ),
                    )
                )
            ).all()
        )
        self._assert_new_relation_period(
            [row.effective_from for row in prior_rows],
            payload.effective_from,
        )
        for row in prior_rows:
            row.effective_to = payload.effective_from - timedelta(days=1)
            row.is_current = False
        await self._session.flush()

        next_version = current_version + 1
        self._session.add_all(
            [
                OrganizationLegalEntity(
                    organization_id=organization_id,
                    legal_entity_id=legal_entity_id,
                    effective_from=payload.effective_from,
                    effective_to=payload.effective_to,
                    version=next_version,
                    is_current=True,
                )
                for legal_entity_id in related_ids
            ]
        )
        await self._session.flush()
        event = await self._record_relation_event(
            organization_id=organization_id,
            event_type="LEGAL_ENTITY_SET",
            effective_date=payload.effective_from,
            command=payload.command,
            version=next_version,
            related_ids=related_ids,
            effective_to=payload.effective_to,
        )
        await self._audit_relation_set(
            action="organization.legal_entities.set",
            organization_id=organization_id,
            reason=payload.command.change_reason,
            version=next_version,
            related_ids=related_ids,
        )
        await self._outbox(
            "organization.legal_entities.set",
            "organization",
            organization_id,
            {
                "organization_id": str(organization_id),
                "event_id": str(event.id),
                "version": next_version,
            },
        )
        return RelationSetView(
            organization_id=organization_id,
            effective_from=payload.effective_from,
            effective_to=payload.effective_to,
            version=next_version,
            related_ids=related_ids,
        )

    async def set_leaders(
        self,
        organization_id: UUID,
        payload: OrganizationLeaderSet,
    ) -> RelationSetView:
        if len(payload.person_ids) > 3:
            raise ApiError(
                status_code=409,
                code="LEADER_LIMIT_EXCEEDED",
                message="同一组织同一期间最多设置三名主负责人",
            )
        related_ids = self._unique_ids(
            payload.person_ids,
            code="LEADER_DUPLICATE",
            message="组织负责人不能重复",
        )
        await self._lock_idempotency(payload.command.idempotency_key)
        existing_event = await self._event_by_idempotency(
            payload.command.idempotency_key
        )
        if existing_event is not None:
            return self._relation_set_from_event(
                existing_event,
                expected_type="LEADER_SET",
            )

        await self._lock_organization(organization_id)
        await self._organization(organization_id)
        for person_id in related_ids:
            person = await self._session.get(Person, person_id)
            if person is None or person.status != "active":
                raise ApiError(
                    status_code=422,
                    code="LEADER_PERSON_NOT_ACTIVE",
                    message="负责人不存在或未启用",
                )

        current_version = await self._relation_version(organization_id, "LEADER_SET")
        self._assert_expected_version(current_version, payload.command)
        prior_rows = list(
            (
                await self._session.scalars(
                    select(OrganizationLeader).where(
                        OrganizationLeader.organization_id == organization_id,
                        or_(
                            OrganizationLeader.effective_to.is_(None),
                            OrganizationLeader.effective_to >= payload.effective_from,
                        ),
                    )
                )
            ).all()
        )
        self._assert_new_relation_period(
            [row.effective_from for row in prior_rows],
            payload.effective_from,
        )
        for row in prior_rows:
            row.effective_to = payload.effective_from - timedelta(days=1)
        await self._session.flush()

        next_version = current_version + 1
        self._session.add_all(
            [
                OrganizationLeader(
                    organization_id=organization_id,
                    person_id=person_id,
                    effective_from=payload.effective_from,
                    effective_to=payload.effective_to,
                    version=next_version,
                    status="active",
                )
                for person_id in related_ids
            ]
        )
        await self._session.flush()
        event = await self._record_relation_event(
            organization_id=organization_id,
            event_type="LEADER_SET",
            effective_date=payload.effective_from,
            command=payload.command,
            version=next_version,
            related_ids=related_ids,
            effective_to=payload.effective_to,
        )
        await self._audit_relation_set(
            action="organization.leaders.set",
            organization_id=organization_id,
            reason=payload.command.change_reason,
            version=next_version,
            related_ids=related_ids,
        )
        await self._outbox(
            "organization.leaders.set",
            "organization",
            organization_id,
            {
                "organization_id": str(organization_id),
                "event_id": str(event.id),
                "version": next_version,
            },
        )
        return RelationSetView(
            organization_id=organization_id,
            effective_from=payload.effective_from,
            effective_to=payload.effective_to,
            version=next_version,
            related_ids=related_ids,
        )

    async def create_bp_membership(
        self,
        payload: BpMembershipCreate,
    ) -> BpMembershipView:
        # ORG-HRG-UNIFIED-20261201: same lock order as department HRG writes.
        await self.lock_hierarchy()
        related_ids = self._unique_ids(
            payload.organization_ids,
            code="BP_SCOPE_DUPLICATE",
            message="BP服务组织不能重复",
        )
        await self._lock_idempotency(payload.command.idempotency_key)
        existing_event = await self._event_by_idempotency(
            payload.command.idempotency_key
        )
        if existing_event is not None:
            if existing_event.event_type != "BP_MEMBERSHIP_CREATE":
                self._raise_idempotency_conflict()
            membership_id = UUID(existing_event.payload["membership_id"])
            return await self._bp_membership_view(membership_id)

        await self._lock_person(payload.person_id)
        person = await self._session.get(Person, payload.person_id)
        if person is None or person.status != "active":
            raise ApiError(
                status_code=422,
                code="BP_PERSON_NOT_ACTIVE",
                message="BP人员不存在或未启用",
            )
        for organization_id in related_ids:
            await self._state_as_of(organization_id, payload.effective_from)

        overlap_filters = [
            PersonBpMembership.person_id == payload.person_id,
            PersonBpMembership.status == "active",
            or_(
                PersonBpMembership.effective_to.is_(None),
                PersonBpMembership.effective_to >= payload.effective_from,
            ),
        ]
        if payload.effective_to is not None:
            overlap_filters.append(
                PersonBpMembership.effective_from <= payload.effective_to
            )
        overlap = await self._session.scalar(
            select(PersonBpMembership.id).where(*overlap_filters).limit(1)
        )
        if overlap is not None:
            raise ApiError(
                status_code=409,
                code="BP_TYPE_OVERLAP",
                message="同一人员同一有效期间只能兼任一类BP",
            )

        current_version = (
            await self._session.scalar(
                select(func.max(PersonBpMembership.version)).where(
                    PersonBpMembership.person_id == payload.person_id
                )
            )
            or 1
        )
        self._assert_expected_version(current_version, payload.command)
        next_version = current_version + 1
        membership = PersonBpMembership(
            person_id=payload.person_id,
            bp_type=payload.bp_type,
            effective_from=payload.effective_from,
            effective_to=payload.effective_to,
            version=next_version,
            status="active",
        )
        self._session.add(membership)
        await self._session.flush()
        await assert_partner_types_exclusive(self._session)
        self._session.add_all(
            [
                BpServiceScope(
                    membership_id=membership.id,
                    organization_id=organization_id,
                    effective_from=payload.effective_from,
                    effective_to=payload.effective_to,
                )
                for organization_id in related_ids
            ]
        )
        await self._session.flush()
        event = await self._record_relation_event(
            organization_id=related_ids[0],
            event_type="BP_MEMBERSHIP_CREATE",
            effective_date=payload.effective_from,
            command=payload.command,
            version=next_version,
            related_ids=related_ids,
            effective_to=payload.effective_to,
            extra_payload={"membership_id": str(membership.id)},
        )
        await self._audit(
            action="organization.bp_membership.create",
            object_type="bp_membership",
            object_id=membership.id,
            reason=payload.command.change_reason,
            before={},
            after={
                "person_id": str(payload.person_id),
                "bp_type": payload.bp_type,
                "organization_ids": [str(item) for item in related_ids],
                "version": next_version,
            },
        )
        await self._outbox(
            "organization.bp_membership.created",
            "person",
            payload.person_id,
            {
                "person_id": str(payload.person_id),
                "membership_id": str(membership.id),
                "event_id": str(event.id),
                "version": next_version,
            },
        )
        return await self._bp_membership_view(membership.id)

    async def set_bp_service_scopes(
        self,
        membership_id: UUID,
        payload: BpServiceScopeSet,
    ) -> BpMembershipView:
        related_ids = self._unique_ids(
            payload.organization_ids,
            code="BP_SCOPE_DUPLICATE",
            message="BP服务组织不能重复",
        )
        await self._lock_idempotency(payload.command.idempotency_key)
        existing_event = await self._event_by_idempotency(
            payload.command.idempotency_key
        )
        if existing_event is not None:
            if (
                existing_event.event_type != "BP_SCOPE_SET"
                or existing_event.payload.get("membership_id") != str(membership_id)
            ):
                self._raise_idempotency_conflict()
        membership = await self._session.get(PersonBpMembership, membership_id)
        if membership is None or membership.status != "active":
            raise ApiError(
                status_code=404,
                code="BP_MEMBERSHIP_NOT_FOUND",
                message="BP兼任关系不存在或已失效",
            )
        await self._lock_person(membership.person_id)
        if payload.effective_from < membership.effective_from or (
            membership.effective_to is not None
            and payload.effective_from > membership.effective_to
        ):
            raise ApiError(
                status_code=422,
                code="BP_SCOPE_PERIOD_INVALID",
                message="BP服务范围生效日期必须位于兼任关系有效期内",
            )
        self._assert_expected_version(membership.version, payload.command)
        for organization_id in related_ids:
            await self._state_as_of(organization_id, payload.effective_from)

        prior_rows = list(
            (
                await self._session.scalars(
                    select(BpServiceScope).where(
                        BpServiceScope.membership_id == membership_id,
                        or_(
                            BpServiceScope.effective_to.is_(None),
                            BpServiceScope.effective_to >= payload.effective_from,
                        ),
                    )
                )
            ).all()
        )
        self._assert_new_relation_period(
            [row.effective_from for row in prior_rows],
            payload.effective_from,
        )
        for row in prior_rows:
            row.effective_to = payload.effective_from - timedelta(days=1)
        await self._session.flush()

        membership.version += 1
        self._session.add_all(
            [
                BpServiceScope(
                    membership_id=membership_id,
                    organization_id=organization_id,
                    effective_from=payload.effective_from,
                    effective_to=payload.effective_to,
                )
                for organization_id in related_ids
            ]
        )
        await self._session.flush()
        event = await self._record_relation_event(
            organization_id=related_ids[0],
            event_type="BP_SCOPE_SET",
            effective_date=payload.effective_from,
            command=payload.command,
            version=membership.version,
            related_ids=related_ids,
            effective_to=payload.effective_to,
            extra_payload={"membership_id": str(membership.id)},
        )
        await self._audit(
            action="organization.bp_scopes.set",
            object_type="bp_membership",
            object_id=membership.id,
            reason=payload.command.change_reason,
            before={},
            after={
                "organization_ids": [str(item) for item in related_ids],
                "version": membership.version,
            },
        )
        await self._outbox(
            "organization.bp_scopes.set",
            "person",
            membership.person_id,
            {
                "person_id": str(membership.person_id),
                "membership_id": str(membership.id),
                "event_id": str(event.id),
                "version": membership.version,
            },
        )
        return await self._bp_membership_view(membership.id)

    async def get_bp_membership(
        self,
        membership_id: UUID,
    ) -> BpMembershipView:
        return await self._bp_membership_view(membership_id)

    async def get_relations(
        self,
        organization_id: UUID,
        effective_at: date,
    ) -> OrganizationRelationsView:
        await self._state_as_of(organization_id, effective_at)
        legal_rows = list(
            (
                await self._session.scalars(
                    select(OrganizationLegalEntity)
                    .where(
                        OrganizationLegalEntity.organization_id == organization_id,
                        OrganizationLegalEntity.effective_from <= effective_at,
                        or_(
                            OrganizationLegalEntity.effective_to.is_(None),
                            OrganizationLegalEntity.effective_to >= effective_at,
                        ),
                    )
                    .order_by(OrganizationLegalEntity.legal_entity_id)
                )
            ).all()
        )
        leader_rows = list(
            (
                await self._session.scalars(
                    select(OrganizationLeader)
                    .where(
                        OrganizationLeader.organization_id == organization_id,
                        OrganizationLeader.effective_from <= effective_at,
                        or_(
                            OrganizationLeader.effective_to.is_(None),
                            OrganizationLeader.effective_to >= effective_at,
                        ),
                    )
                    .order_by(OrganizationLeader.person_id)
                )
            ).all()
        )
        bp_membership_ids = list(
            (
                await self._session.scalars(
                    select(PersonBpMembership.id)
                    .join(
                        BpServiceScope,
                        BpServiceScope.membership_id == PersonBpMembership.id,
                    )
                    .where(
                        BpServiceScope.organization_id == organization_id,
                        BpServiceScope.effective_from <= effective_at,
                        or_(
                            BpServiceScope.effective_to.is_(None),
                            BpServiceScope.effective_to >= effective_at,
                        ),
                        PersonBpMembership.effective_from <= effective_at,
                        or_(
                            PersonBpMembership.effective_to.is_(None),
                            PersonBpMembership.effective_to >= effective_at,
                        ),
                        PersonBpMembership.status == "active",
                    )
                    .distinct()
                    .order_by(PersonBpMembership.id)
                )
            ).all()
        )
        # ORG-HRG-20261119: resolve the same effective period as leaders, including future plans.
        hrg_ids = list((await self._session.scalars(select(OrganizationHrg.person_id).where(
            OrganizationHrg.organization_id == organization_id,
            OrganizationHrg.effective_from <= effective_at,
            or_(OrganizationHrg.effective_to.is_(None), OrganizationHrg.effective_to >= effective_at),
        ).order_by(OrganizationHrg.person_id))).all())
        legal_ids = [row.legal_entity_id for row in legal_rows]
        leader_ids = [row.person_id for row in leader_rows]
        planned = (await self._session.scalars(select(OrganizationEvent).where(OrganizationEvent.organization_id == organization_id, OrganizationEvent.event_type == "VERSION_CHANGE", OrganizationEvent.status == "planned", OrganizationEvent.effective_date <= effective_at).order_by(OrganizationEvent.effective_date))).all()
        for event in planned:
            if event.payload.get("legal_entity_ids") is not None:
                legal_ids = [UUID(value) for value in event.payload["legal_entity_ids"]]
            if event.payload.get("leader_person_ids") is not None:
                leader_ids = [UUID(value) for value in event.payload["leader_person_ids"]]
            if event.payload.get("hrg_person_ids") is not None:
                hrg_ids = [UUID(value) for value in event.payload["hrg_person_ids"]]
        return OrganizationRelationsView(
            hrg_person_ids=hrg_ids,
            hrg_version=await self._relation_version_as_of(organization_id, "HRG_SET", effective_at),
            effective_at=effective_at,
            legal_entity_ids=legal_ids,
            legal_entity_version=await self._relation_version_as_of(
                organization_id,
                "LEGAL_ENTITY_SET",
                effective_at,
            ),
            leader_person_ids=leader_ids,
            leader_version=await self._relation_version_as_of(
                organization_id,
                "LEADER_SET",
                effective_at,
            ),
            bp_membership_ids=bp_membership_ids,
        )

    async def create_cost_center(
        self,
        payload: CostCenterCreate,
    ) -> CostCenterView:
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:cost_center_code))"),
            {"cost_center_code": f"corehr:cost-center:{payload.code}"},
        )
        existing = await self._session.scalar(
            select(CostCenter).where(CostCenter.code == payload.code)
        )
        if existing is not None:
            raise ApiError(
                status_code=409,
                code="COST_CENTER_CODE_CONFLICT",
                message="成本中心代码已存在",
            )
        cost_center = CostCenter(
            **payload.model_dump(),
            status="active",
            version=1,
        )
        self._session.add(cost_center)
        await self._session.flush()
        await self._audit(
            action="organization.cost_center.create",
            object_type="cost_center",
            object_id=cost_center.id,
            reason="创建成本中心",
            before={},
            after={
                "code": cost_center.code,
                "name": cost_center.name,
                "effective_from": cost_center.effective_from.isoformat(),
            },
        )
        await self._outbox(
            "organization.cost_center.created",
            "cost_center",
            cost_center.id,
            {"cost_center_id": str(cost_center.id), "version": 1},
        )
        return CostCenterView.model_validate(cost_center)

    async def edit_cost_center(self, center_id: UUID, payload: CostCenterEdit) -> CostCenterView:
        # EDIT-UNUSED-20261126: serialize corrections with allocation writes; no historical identity rewrite.
        await self.lock_hierarchy()
        row = await self._session.get(CostCenter, center_id, with_for_update=True)
        if row is None:
            raise ApiError(status_code=404, code="COST_CENTER_NOT_FOUND", message="成本中心不存在")
        if row.effective_to is not None and row.effective_to < self.business_date():
            raise ApiError(status_code=409, code="HISTORICAL_RECORD_READ_ONLY", message="历史成本中心不可编辑")
        if row.version != payload.expected_version:
            raise ApiError(status_code=409, code="VERSION_CONFLICT", message="成本中心已更新，请刷新后重试")
        changes = payload.model_dump(exclude={"expected_version"})
        before = {key: getattr(row, key) for key in changes}
        structural = any(value != before[key] for key, value in changes.items() if key != "name")
        if structural and await self._session.scalar(select(OrganizationCostAllocation.id).where(OrganizationCostAllocation.cost_center_id == center_id).limit(1)):
            raise ApiError(status_code=409, code="COST_CENTER_IN_USE", message="成本中心已被分摊引用，仅可修改名称")
        await self._session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:cost_center_code))"), {"cost_center_code": f"corehr:cost-center:{payload.code}"})
        if await self._session.scalar(select(CostCenter.id).where(CostCenter.code == payload.code, CostCenter.id != center_id)):
            raise ApiError(status_code=409, code="COST_CENTER_CODE_CONFLICT", message="成本中心代码已存在")
        for key, value in changes.items():
            setattr(row, key, value)
        row.version += 1
        await self._session.flush()
        await self._audit(action="organization.cost_center.edit", object_type="cost_center", object_id=row.id,
            reason="直接编辑（系统记录）", before={k: str(v) if isinstance(v, date) else v for k, v in before.items()},
            after=payload.model_dump(mode="json", exclude={"expected_version"}))
        return CostCenterView.model_validate(row)

    async def list_cost_centers(self) -> list[CostCenterView]:
        items = (
            await self._session.scalars(
                select(CostCenter).order_by(CostCenter.code)
            )
        ).all()
        return [CostCenterView.model_validate(item) for item in items]

    async def set_cost_allocation(
        self,
        organization_id: UUID,
        payload: CostAllocationSet,
    ) -> CostAllocationView:
        await self.lock_hierarchy()
        await self._lock_idempotency(payload.command.idempotency_key)
        existing_event = await self._event_by_idempotency(
            payload.command.idempotency_key
        )
        if existing_event is not None:
            if (
                existing_event.event_type != "COST_ALLOCATION_SET"
                or existing_event.organization_id != organization_id
            ):
                self._raise_idempotency_conflict()
            return await self.get_cost_allocation_as_of(
                organization_id,
                existing_event.effective_date,
            )

        cost_center_ids = self._unique_ids(
            [line.cost_center_id for line in payload.lines],
            code="COST_CENTER_DUPLICATE",
            message="同一分摊版本不能重复使用成本中心",
        )
        try:
            assert_allocation_total(
                [line.allocation_percent for line in payload.lines]
            )
        except DomainViolation as exc:
            self._raise_validation_domain(exc)

        await self._lock_organization(organization_id)
        await self._state_as_of(organization_id, payload.effective_from)
        for cost_center_id in cost_center_ids:
            cost_center = await self._session.get(CostCenter, cost_center_id)
            if (
                cost_center is None
                or cost_center.status != "active"
                or cost_center.effective_from > payload.effective_from
                or (
                    cost_center.effective_to is not None
                    and cost_center.effective_to < payload.effective_from
                )
            ):
                raise ApiError(
                    status_code=422,
                    code="COST_CENTER_NOT_EFFECTIVE",
                    message="成本中心不存在或在指定日期无效",
                )

        current_version = await self._relation_version(
            organization_id,
            "COST_ALLOCATION_SET",
        )
        self._assert_expected_version(current_version, payload.command)
        prior_rows = list(
            (
                await self._session.scalars(
                    select(OrganizationCostAllocation).where(
                        OrganizationCostAllocation.organization_id == organization_id,
                        or_(
                            OrganizationCostAllocation.effective_to.is_(None),
                            OrganizationCostAllocation.effective_to
                            >= payload.effective_from,
                        ),
                    )
                )
            ).all()
        )
        before = (
            {
                "version": max(row.version for row in prior_rows),
                "lines": [
                    {
                        "cost_center_id": str(row.cost_center_id),
                        "allocation_percent": str(row.allocation_percent),
                    }
                    for row in prior_rows
                ],
            }
            if prior_rows
            else {}
        )
        self._assert_new_relation_period(
            [row.effective_from for row in prior_rows],
            payload.effective_from,
        )
        for row in prior_rows:
            row.effective_to = payload.effective_from - timedelta(days=1)
            row.is_current = False
        await self._session.flush()

        next_version = current_version + 1
        self._session.add_all(
            [
                OrganizationCostAllocation(
                    organization_id=organization_id,
                    cost_center_id=line.cost_center_id,
                    allocation_percent=line.allocation_percent,
                    effective_from=payload.effective_from,
                    effective_to=payload.effective_to,
                    version=next_version,
                    is_current=True,
                )
                for line in payload.lines
            ]
        )
        await self._session.flush()
        event = await self._record_relation_event(
            organization_id=organization_id,
            event_type="COST_ALLOCATION_SET",
            effective_date=payload.effective_from,
            effective_to=payload.effective_to,
            command=payload.command,
            version=next_version,
            related_ids=cost_center_ids,
        )
        await self._audit(
            action="organization.cost_allocation.set",
            object_type="organization",
            object_id=organization_id,
            reason=payload.command.change_reason,
            before=before,
            after={
                "version": next_version,
                "lines": [
                    {
                        "cost_center_id": str(line.cost_center_id),
                        "allocation_percent": str(line.allocation_percent),
                    }
                    for line in payload.lines
                ],
            },
        )
        await self._outbox(
            "organization.cost_allocation.set",
            "organization",
            organization_id,
            {
                "organization_id": str(organization_id),
                "event_id": str(event.id),
                "version": next_version,
            },
        )
        return await self.get_cost_allocation_as_of(
            organization_id,
            payload.effective_from,
        )

    async def get_cost_allocation_as_of(
        self,
        organization_id: UUID,
        effective_at: date,
    ) -> CostAllocationView:
        await self._state_as_of(organization_id, effective_at)
        rows = list(
            (
                await self._session.scalars(
                    select(OrganizationCostAllocation)
                    .where(
                        OrganizationCostAllocation.organization_id == organization_id,
                        OrganizationCostAllocation.effective_from <= effective_at,
                        or_(
                            OrganizationCostAllocation.effective_to.is_(None),
                            OrganizationCostAllocation.effective_to >= effective_at,
                        ),
                    )
                    .order_by(OrganizationCostAllocation.cost_center_id)
                )
            ).all()
        )
        if not rows:
            raise ApiError(
                status_code=404,
                code="COST_ALLOCATION_NOT_FOUND",
                message="指定日期没有成本分摊版本",
            )
        return CostAllocationView(
            organization_id=organization_id,
            effective_at=effective_at,
            version=max(row.version for row in rows),
            lines=[
                CostAllocationLine(
                    cost_center_id=row.cost_center_id,
                    allocation_percent=row.allocation_percent,
                )
                for row in rows
            ],
        )

    async def set_revenue_target(
        self,
        organization_id: UUID,
        payload: RevenueTargetSet,
    ) -> RevenueTargetView:
        await self._lock_idempotency(payload.command.idempotency_key)
        existing_event = await self._event_by_idempotency(
            payload.command.idempotency_key
        )
        if existing_event is not None:
            if (
                existing_event.event_type != "REVENUE_TARGET_SET"
                or existing_event.organization_id != organization_id
                or int(existing_event.payload.get("year", 0)) != payload.year
                or existing_event.payload.get("currency_code") != payload.currency_code
            ):
                self._raise_idempotency_conflict()
            return await self._revenue_target_view(
                UUID(existing_event.payload["revenue_target_id"])
            )

        month_values: dict[int, Decimal] = {}
        for month in payload.months:
            if month.month in month_values:
                raise ApiError(
                    status_code=422,
                    code="REVENUE_MONTH_SET_INVALID",
                    message="收入目标月份不能重复",
                )
            month_values[month.month] = month.amount
        try:
            assert_revenue_total(payload.annual_amount, month_values)
        except DomainViolation as exc:
            self._raise_validation_domain(exc)

        await self._lock_organization(organization_id)
        await self._state_as_of(organization_id, self.business_date())
        current_target = await self._session.scalar(
            select(RevenueTarget)
            .where(
                RevenueTarget.organization_id == organization_id,
                RevenueTarget.year == payload.year,
                RevenueTarget.currency_code == payload.currency_code,
                RevenueTarget.is_current.is_(True),
            )
            .order_by(RevenueTarget.version.desc())
            .limit(1)
        )
        current_version = current_target.version if current_target is not None else 1
        self._assert_expected_version(current_version, payload.command)
        before: dict[str, Any] = {}
        if current_target is not None:
            prior_months = (
                await self._session.scalars(
                    select(RevenueTargetMonth)
                    .where(
                        RevenueTargetMonth.revenue_target_id == current_target.id
                    )
                    .order_by(RevenueTargetMonth.month)
                )
            ).all()
            before = {
                "revenue_target_id": str(current_target.id),
                "year": current_target.year,
                "currency_code": current_target.currency_code,
                "annual_amount": str(current_target.annual_amount),
                "months": [
                    {"month": row.month, "amount": str(row.amount)}
                    for row in prior_months
                ],
                "version": current_target.version,
            }
            current_target.is_current = False
            await self._session.flush()

        next_version = current_version + 1
        target = RevenueTarget(
            organization_id=organization_id,
            year=payload.year,
            currency_code=payload.currency_code,
            annual_amount=payload.annual_amount,
            version=next_version,
            is_current=True,
            change_reason=payload.command.change_reason,
        )
        self._session.add(target)
        await self._session.flush()
        self._session.add_all(
            [
                RevenueTargetMonth(
                    revenue_target_id=target.id,
                    month=month,
                    amount=amount,
                )
                for month, amount in sorted(month_values.items())
            ]
        )
        await self._session.flush()
        event = await self._record_relation_event(
            organization_id=organization_id,
            event_type="REVENUE_TARGET_SET",
            effective_date=self.business_date(),
            command=payload.command,
            version=next_version,
            related_ids=[target.id],
            extra_payload={
                "revenue_target_id": str(target.id),
                "year": payload.year,
                "currency_code": payload.currency_code,
            },
        )
        await self._audit(
            action="organization.revenue_target.set",
            object_type="organization",
            object_id=organization_id,
            reason=payload.command.change_reason,
            before=before,
            after={
                "revenue_target_id": str(target.id),
                "year": payload.year,
                "currency_code": payload.currency_code,
                "annual_amount": str(payload.annual_amount),
                "version": next_version,
            },
        )
        await self._outbox(
            "organization.revenue_target.set",
            "organization",
            organization_id,
            {
                "organization_id": str(organization_id),
                "revenue_target_id": str(target.id),
                "event_id": str(event.id),
                "version": next_version,
            },
        )
        return await self._revenue_target_view(target.id)

    async def get_revenue_targets(
        self,
        organization_id: UUID,
        year: int,
    ) -> list[RevenueTargetView]:
        result = await self.aggregate_revenue_tree(
            organization_id,
            year,
            include_descendants=False,
        )
        return result.targets

    async def aggregate_revenue_tree(
        self,
        organization_id: UUID,
        year: int,
        *,
        include_descendants: bool,
    ) -> RevenueAggregationView:
        await self._organization(organization_id)
        organization_ids = {organization_id}
        if include_descendants:
            parents = await self._parent_map_as_of(self.business_date())
            pending = [organization_id]
            while pending:
                parent_id = pending.pop()
                children = [
                    child_id
                    for child_id, candidate_parent in parents.items()
                    if candidate_parent == parent_id and child_id not in organization_ids
                ]
                organization_ids.update(children)
                pending.extend(children)

        targets = list(
            (
                await self._session.scalars(
                    select(RevenueTarget).where(
                        RevenueTarget.organization_id.in_(organization_ids),
                        RevenueTarget.year == year,
                        RevenueTarget.is_current.is_(True),
                    )
                )
            ).all()
        )
        month_rows = (
            list(
                (
                    await self._session.scalars(
                        select(RevenueTargetMonth)
                        .where(
                            RevenueTargetMonth.revenue_target_id.in_(
                                [target.id for target in targets]
                            )
                        )
                        .order_by(
                            RevenueTargetMonth.revenue_target_id,
                            RevenueTargetMonth.month,
                        )
                    )
                ).all()
            )
            if targets
            else []
        )
        months_by_target: dict[UUID, list[RevenueTargetMonth]] = {}
        for month_row in month_rows:
            months_by_target.setdefault(month_row.revenue_target_id, []).append(
                month_row
            )

        totals: dict[str, RevenueCurrencyTotal] = {}
        own_targets: list[RevenueTargetView] = []
        for target in targets:
            target_months = months_by_target.get(target.id, [])
            currency_total = totals.setdefault(
                target.currency_code,
                RevenueCurrencyTotal(
                    annual_amount=Decimal("0.0000"),
                    months={month: Decimal("0.0000") for month in range(1, 13)},
                ),
            )
            currency_total.annual_amount += target.annual_amount
            for month_row in target_months:
                currency_total.months[month_row.month] += month_row.amount
            if target.organization_id == organization_id:
                own_targets.append(
                    RevenueTargetView(
                        id=target.id,
                        organization_id=target.organization_id,
                        year=target.year,
                        currency_code=target.currency_code,
                        annual_amount=target.annual_amount,
                        months=[
                            RevenueTargetMonthInput(
                                month=row.month,
                                amount=row.amount,
                            )
                            for row in target_months
                        ],
                        version=target.version,
                    )
                )

        return RevenueAggregationView(
            organization_id=organization_id,
            year=year,
            include_descendants=include_descendants,
            targets=sorted(own_targets, key=lambda item: item.currency_code),
            totals_by_currency=totals,
        )

    async def _state_as_of(
        self,
        organization_id: UUID,
        effective_at: date,
    ) -> dict[str, Any]:
        await self._organization(organization_id)
        version = await self._session.scalar(
            select(OrganizationVersion)
            .where(
                OrganizationVersion.organization_id == organization_id,
                OrganizationVersion.effective_from <= effective_at,
                or_(
                    OrganizationVersion.effective_to.is_(None),
                    OrganizationVersion.effective_to >= effective_at,
                ),
            )
            .order_by(OrganizationVersion.version.desc())
            .limit(1)
        )
        if version is None:
            raise ApiError(
                status_code=404,
                code="ORGANIZATION_NOT_EFFECTIVE",
                message="指定日期没有有效组织版本",
            )
        state: dict[str, Any] = {
            "name": version.name,
            "organization_type_id": version.organization_type_id,
            "parent_organization_id": version.parent_organization_id,
            "country_code": version.country_code,
            "status": version.status,
            "effective_from": version.effective_from,
            "effective_to": version.effective_to,
            "version": version.version,
        }
        planned_events = (
            await self._session.scalars(
                select(OrganizationEvent)
                .where(
                    OrganizationEvent.organization_id == organization_id,
                    OrganizationEvent.event_type == "VERSION_CHANGE",
                    OrganizationEvent.status == "planned",
                    OrganizationEvent.effective_date <= effective_at,
                )
                .order_by(
                    OrganizationEvent.effective_date,
                    OrganizationEvent.expected_version,
                )
            )
        ).all()
        for event in planned_events:
            state.update(
                {
                    "name": event.payload["name"],
                    "organization_type_id": UUID(event.payload["organization_type_id"]),
                    "parent_organization_id": (
                        UUID(event.payload["parent_organization_id"])
                        if event.payload["parent_organization_id"]
                        else None
                    ),
                    "country_code": event.payload["country_code"],
                    "status": event.payload["status"],
                    "effective_from": event.effective_date,
                    "effective_to": None,
                    "version": event.expected_version + 1,
                }
            )
        return state

    async def _parent_map_as_of(self, effective_at: date) -> dict[UUID, UUID | None]:
        if self._hierarchy_versions is None:
            self._hierarchy_versions = list(
                (
                    await self._session.scalars(
                        select(OrganizationVersion).order_by(
                            OrganizationVersion.effective_from,
                            OrganizationVersion.version,
                        )
                    )
                ).all()
            )
        if self._hierarchy_events is None:
            self._hierarchy_events = list(
                (
                    await self._session.scalars(
                        select(OrganizationEvent)
                        .where(
                            OrganizationEvent.event_type == "VERSION_CHANGE",
                            OrganizationEvent.status == "planned",
                        )
                        .order_by(
                            OrganizationEvent.effective_date,
                            OrganizationEvent.expected_version,
                        )
                    )
                ).all()
            )

        parents: dict[UUID, UUID | None] = {}
        for version in self._hierarchy_versions:
            if version.effective_from <= effective_at and (
                version.effective_to is None or version.effective_to >= effective_at
            ):
                parents[version.organization_id] = version.parent_organization_id
        for event in self._hierarchy_events:
            if event.status != "planned" or event.effective_date > effective_at:
                continue
            parent_id = event.payload.get("parent_organization_id")
            parents[event.organization_id] = UUID(parent_id) if parent_id else None
        return parents

    async def _require_active_parent(
        self,
        organization_id: UUID,
        effective_at: date,
    ) -> None:
        state = await self._state_as_of(organization_id, effective_at)
        if state["status"] != "active":
            raise ApiError(
                status_code=422,
                code="ORGANIZATION_PARENT_NOT_ACTIVE",
                message="上级组织在生效日期未启用",
            )

    async def _validate_version_target(
        self,
        organization_id: UUID,
        parent_organization_id: UUID | None,
        organization_type_id: UUID,
        effective_date: date,
        *,
        current_organization_type_id: UUID | None = None,
    ) -> None:
        """校验组织版本的落点是否合法。

        Requirement: D-109 — 排期与生效必须共用同一套校验：组织类型启用、
        上级组织在生效日期有效、上下级关系不成环。生效时复检是最后一道闸门，
        排期到生效之间上级可能被停用或撤销。

        current_organization_type_id 允许调用方直接给出"当前类型"，
        避免生效校验把正在生效的事件自身当成当前状态。
        """
        if current_organization_type_id is None:
            current_state = await self._state_as_of(organization_id, effective_date)
            current_organization_type_id = current_state["organization_type_id"]
        organization_type = await self._organization_type(
            organization_type_id,
            active_required=False,
        )
        if (
            not organization_type.is_active
            and organization_type_id != current_organization_type_id
        ):
            raise ApiError(
                status_code=422,
                code="ORGANIZATION_TYPE_NOT_ACTIVE",
                message="组织类型未启用",
            )
        if parent_organization_id is not None:
            await self._require_active_parent(
                parent_organization_id,
                effective_date,
            )

        parents = await self._parent_map_as_of(effective_date)
        parents[organization_id] = parent_organization_id
        try:
            assert_no_cycle(
                organization_id,
                parent_organization_id,
                parents,
            )
        except DomainViolation as exc:
            self._raise_domain(exc)

    async def _aggregate_version(self, organization_id: UUID) -> int:
        cached = self._aggregate_versions.get(organization_id)
        if cached is not None:
            return cached
        actual = await self._latest_actual_version(organization_id)
        last_expected = await self._session.scalar(
            select(func.max(OrganizationEvent.expected_version)).where(
                OrganizationEvent.organization_id == organization_id,
                OrganizationEvent.event_type == "VERSION_CHANGE",
                OrganizationEvent.status == "planned",
            )
        )
        aggregate_version = max(
            actual.version,
            (last_expected + 1) if last_expected else 0,
        )
        self._aggregate_versions[organization_id] = aggregate_version
        return aggregate_version

    async def _latest_actual_version(
        self,
        organization_id: UUID,
    ) -> OrganizationVersion:
        version = await self._session.scalar(
            select(OrganizationVersion)
            .where(OrganizationVersion.organization_id == organization_id)
            .order_by(OrganizationVersion.version.desc())
            .limit(1)
        )
        if version is None:
            raise ApiError(
                status_code=404,
                code="ORGANIZATION_VERSION_NOT_FOUND",
                message="组织版本不存在",
            )
        return version

    async def _apply_event(self, event: OrganizationEvent) -> None:
        latest = await self._latest_actual_version(event.organization_id)
        if latest.version != event.expected_version:
            self._raise_version_conflict(latest.version, event.expected_version)
        # Requirement: D-109 — 生效时重新校验：排期到生效之间上级可能已被停用、
        # 撤销或改级，事件不得再落库。校验必须早于任何版本写入，
        # 失败时不得产生 effective_to 收口、新版本或 applied 状态。
        if event.effective_date <= latest.effective_from:
            raise ApiError(
                status_code=422,
                code="EFFECTIVE_DATE_INVALID",
                message="新版本生效日期必须晚于当前版本起始日期",
            )
        parent_organization_id = (
            UUID(event.payload["parent_organization_id"])
            if event.payload["parent_organization_id"]
            else None
        )
        await self._validate_version_target(
            event.organization_id,
            parent_organization_id,
            UUID(event.payload["organization_type_id"]),
            event.effective_date,
            current_organization_type_id=latest.organization_type_id,
        )
        before = self._version_payload(latest, None)
        await self._write_inline_relations(event.organization_id, event.payload, event.effective_date, event.change_reason)
        latest.effective_to = event.effective_date - timedelta(days=1)
        latest.is_current = False
        await self._session.flush()

        next_version = OrganizationVersion(
            organization_id=event.organization_id,
            version=latest.version + 1,
            name=event.payload["name"],
            organization_type_id=UUID(event.payload["organization_type_id"]),
            parent_organization_id=(
                UUID(event.payload["parent_organization_id"])
                if event.payload["parent_organization_id"]
                else None
            ),
            country_code=event.payload["country_code"],
            status=event.payload["status"],
            effective_from=event.effective_date,
            effective_to=None,
            is_current=event.effective_date <= self.business_date(),
            change_reason=event.change_reason,
        )
        self._session.add(next_version)
        event.status = "applied"
        event.applied_at = datetime.now(UTC)
        await self._session.flush()
        await assert_partner_types_exclusive(self._session)
        if self._hierarchy_versions is not None:
            self._hierarchy_versions.append(next_version)
        await self._session.refresh(event)
        await self._audit(
            action="organization.version.apply",
            object_type="organization",
            object_id=event.organization_id,
            reason=event.change_reason,
            before=before,
            after=self._version_payload(next_version, None),
        )
        await self._outbox(
            "organization.version.applied",
            "organization",
            event.organization_id,
            {
                "organization_id": str(event.organization_id),
                "event_id": str(event.id),
                "version": next_version.version,
            },
        )

    async def _relation_version(
        self,
        organization_id: UUID,
        event_type: str,
    ) -> int:
        last_expected = await self._session.scalar(
            select(func.max(OrganizationEvent.expected_version)).where(
                OrganizationEvent.organization_id == organization_id,
                OrganizationEvent.event_type == event_type,
                OrganizationEvent.status == "applied",
            )
        )
        return (last_expected + 1) if last_expected is not None else 1

    async def _relation_version_as_of(
        self,
        organization_id: UUID,
        event_type: str,
        effective_at: date,
    ) -> int:
        event = await self._session.scalar(
            select(OrganizationEvent)
            .where(
                OrganizationEvent.organization_id == organization_id,
                OrganizationEvent.event_type == event_type,
                OrganizationEvent.status == "applied",
                OrganizationEvent.effective_date <= effective_at,
            )
            .order_by(
                OrganizationEvent.effective_date.desc(),
                OrganizationEvent.created_at.desc(),
            )
            .limit(1)
        )
        return int(event.payload["version"]) if event is not None else 1

    async def _record_relation_event(
        self,
        *,
        organization_id: UUID,
        event_type: str,
        effective_date: date,
        command: VersionCommand,
        version: int,
        related_ids: list[UUID],
        effective_to: date | None = None,
        extra_payload: dict[str, Any] | None = None,
    ) -> OrganizationEvent:
        event_payload: dict[str, Any] = {
            "version": version,
            "related_ids": [str(item) for item in related_ids],
            "effective_to": effective_to.isoformat() if effective_to else None,
        }
        if extra_payload:
            event_payload.update(extra_payload)
        event = OrganizationEvent(
            organization_id=organization_id,
            event_type=event_type,
            effective_date=effective_date,
            status="applied",
            payload=event_payload,
            expected_version=command.expected_version,
            idempotency_key=command.idempotency_key,
            change_reason=command.change_reason,
            applied_at=datetime.now(UTC),
        )
        self._session.add(event)
        await self._session.flush()
        return event

    def _relation_set_from_event(
        self,
        event: OrganizationEvent,
        *,
        expected_type: str,
    ) -> RelationSetView:
        if event.event_type != expected_type:
            self._raise_idempotency_conflict()
        return RelationSetView(
            organization_id=event.organization_id,
            effective_from=event.effective_date,
            effective_to=(
                date.fromisoformat(event.payload["effective_to"])
                if event.payload.get("effective_to")
                else None
            ),
            version=int(event.payload["version"]),
            related_ids=[UUID(item) for item in event.payload["related_ids"]],
        )

    async def _audit_relation_set(
        self,
        *,
        action: str,
        organization_id: UUID,
        reason: str,
        version: int,
        related_ids: list[UUID],
    ) -> None:
        await self._audit(
            action=action,
            object_type="organization",
            object_id=organization_id,
            reason=reason,
            before={},
            after={
                "version": version,
                "related_ids": [str(item) for item in related_ids],
            },
        )

    async def _bp_membership_view(
        self,
        membership_id: UUID,
    ) -> BpMembershipView:
        membership = await self._session.get(PersonBpMembership, membership_id)
        if membership is None:
            raise ApiError(
                status_code=404,
                code="BP_MEMBERSHIP_NOT_FOUND",
                message="BP兼任关系不存在",
            )
        latest_scope_date = await self._session.scalar(
            select(func.max(BpServiceScope.effective_from)).where(
                BpServiceScope.membership_id == membership_id
            )
        )
        organization_ids: list[UUID] = []
        if latest_scope_date is not None:
            organization_ids = list(
                (
                    await self._session.scalars(
                        select(BpServiceScope.organization_id)
                        .where(
                            BpServiceScope.membership_id == membership_id,
                            BpServiceScope.effective_from == latest_scope_date,
                        )
                        .order_by(BpServiceScope.organization_id)
                    )
                ).all()
            )
        return BpMembershipView(
            id=membership.id,
            person_id=membership.person_id,
            bp_type=membership.bp_type,
            organization_ids=organization_ids,
            effective_from=membership.effective_from,
            effective_to=membership.effective_to,
            version=membership.version,
            status=membership.status,
        )

    async def _revenue_target_view(
        self,
        target_id: UUID,
    ) -> RevenueTargetView:
        target = await self._session.get(RevenueTarget, target_id)
        if target is None:
            raise ApiError(
                status_code=404,
                code="REVENUE_TARGET_NOT_FOUND",
                message="收入目标不存在",
            )
        month_rows = (
            await self._session.scalars(
                select(RevenueTargetMonth)
                .where(RevenueTargetMonth.revenue_target_id == target_id)
                .order_by(RevenueTargetMonth.month)
            )
        ).all()
        return RevenueTargetView(
            id=target.id,
            organization_id=target.organization_id,
            year=target.year,
            currency_code=target.currency_code,
            annual_amount=target.annual_amount,
            months=[
                RevenueTargetMonthInput(month=row.month, amount=row.amount)
                for row in month_rows
            ],
            version=target.version,
        )

    @staticmethod
    def _unique_ids(
        values: list[UUID],
        *,
        code: str,
        message: str,
    ) -> list[UUID]:
        if len(set(values)) != len(values):
            raise ApiError(status_code=422, code=code, message=message)
        return values

    @staticmethod
    def _assert_new_relation_period(
        prior_starts: list[date],
        effective_from: date,
    ) -> None:
        if any(start >= effective_from for start in prior_starts):
            raise ApiError(
                status_code=422,
                code="EFFECTIVE_DATE_SEQUENCE_INVALID",
                message="新关系版本的生效日期必须晚于已有有效版本",
            )

    @staticmethod
    def _assert_expected_version(
        current_version: int,
        command: VersionCommand,
    ) -> None:
        if command.expected_version != current_version:
            OrganizationService._raise_version_conflict(
                current_version,
                command.expected_version,
            )

    async def _lock_person(self, person_id: UUID) -> None:
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:person_key))"),
            {"person_key": f"corehr:person:{person_id}"},
        )

    async def _organization(self, organization_id: UUID) -> Organization:
        organization = await self._session.get(Organization, organization_id)
        if organization is None:
            raise ApiError(
                status_code=404,
                code="ORGANIZATION_NOT_FOUND",
                message="组织不存在",
            )
        return organization

    async def _organization_type(
        self,
        type_id: UUID,
        *,
        active_required: bool,
    ) -> OrganizationType:
        organization_type = await self._session.get(OrganizationType, type_id)
        if organization_type is None:
            raise ApiError(
                status_code=422,
                code="ORGANIZATION_TYPE_NOT_FOUND",
                message="组织类型不存在",
            )
        if active_required and not organization_type.is_active:
            raise ApiError(
                status_code=422,
                code="ORGANIZATION_TYPE_NOT_ACTIVE",
                message="组织类型未启用",
            )
        return organization_type

    async def _event_by_idempotency(
        self,
        idempotency_key: UUID,
    ) -> OrganizationEvent | None:
        return await self._session.scalar(
            select(OrganizationEvent).where(
                OrganizationEvent.idempotency_key == idempotency_key
            )
        )

    async def _lock_organization(self, organization_id: UUID) -> None:
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:aggregate_key))"),
            {"aggregate_key": f"corehr:organization:{organization_id}"},
        )

    async def lock_hierarchy(self) -> None:
        if self._hierarchy_locked:
            return
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:hierarchy_key))"),
            {"hierarchy_key": "corehr:organization-hierarchy"},
        )
        self._hierarchy_locked = True

    async def aggregate_version(self, organization_id: UUID) -> int:
        return await self._aggregate_version(organization_id)

    def reset_hierarchy_projection(self) -> None:
        self._hierarchy_versions = None
        self._hierarchy_events = None
        self._aggregate_versions.clear()

    async def _lock_idempotency(self, idempotency_key: UUID) -> None:
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:idempotency_key))"),
            {"idempotency_key": f"corehr:idempotency:{idempotency_key}"},
        )

    async def _audit(
        self,
        *,
        action: str,
        object_type: str,
        object_id: UUID,
        reason: str,
        before: dict[str, Any],
        after: dict[str, Any],
    ) -> None:
        self._session.add(
            AuditLog(
                occurred_at=datetime.now(UTC),
                actor_id=self._actor_id,
                trace_id=self._trace_id,
                action=action,
                object_type=object_type,
                object_id=object_id,
                reason=reason,
                before_payload=before,
                after_payload=after,
                source="api",
            )
        )
        await self._session.flush()

    async def _outbox(
        self,
        event_type: str,
        aggregate_type: str,
        aggregate_id: UUID,
        payload: dict[str, Any],
    ) -> None:
        self._session.add(
            OutboxEvent(
                event_type=event_type,
                aggregate_type=aggregate_type,
                aggregate_id=aggregate_id,
                payload=payload,
                occurred_at=datetime.now(UTC),
                attempt_count=0,
            )
        )
        await self._session.flush()

    @staticmethod
    def _type_payload(organization_type: OrganizationType) -> dict[str, Any]:
        return {
            "code": organization_type.code,
            "name": organization_type.name,
            "sort_order": organization_type.sort_order,
            "is_active": organization_type.is_active,
        }

    @staticmethod
    def _version_payload(
        version: OrganizationVersion,
        code: str | None,
    ) -> dict[str, Any]:
        result: dict[str, Any] = {
            "organization_id": str(version.organization_id),
            "version": version.version,
            "name": version.name,
            "organization_type_id": str(version.organization_type_id),
            "parent_organization_id": (
                str(version.parent_organization_id)
                if version.parent_organization_id
                else None
            ),
            "country_code": version.country_code,
            "status": version.status,
            "effective_from": version.effective_from.isoformat(),
            "effective_to": (
                version.effective_to.isoformat() if version.effective_to else None
            ),
        }
        if code is not None:
            result["code"] = code
        return result

    @staticmethod
    def _raise_version_conflict(expected: int, received: int) -> None:
        raise ApiError(
            status_code=409,
            code="VERSION_CONFLICT",
            message="数据版本已变化，请刷新后重试",
            details=[{"expected": expected, "received": received}],
        )

    @staticmethod
    def _raise_idempotency_conflict() -> None:
        raise ApiError(
            status_code=409,
            code="IDEMPOTENCY_KEY_CONFLICT",
            message="幂等键已被其他命令使用",
        )

    @staticmethod
    def _raise_domain(exc: DomainViolation) -> None:
        raise ApiError(
            status_code=409,
            code=exc.code,
            message=exc.message,
        ) from exc

    @staticmethod
    def _raise_validation_domain(exc: DomainViolation) -> None:
        raise ApiError(
            status_code=422,
            code=exc.code,
            message=exc.message,
        ) from exc
