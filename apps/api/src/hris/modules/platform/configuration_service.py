# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from datetime import UTC, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, text, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from hris.core.errors import ApiError
from hris.core.config import get_settings
from hris.modules.platform.configuration_schemas import (
    DictionaryCreate,
    DictionaryUpdate,
    DictionaryItemCreate,
    DictionaryItemUpdate,
)
from hris.modules.platform.models import DataDictionary, DataDictionaryItem
from hris.modules.platform.import_models import ImportBatchRow
from hris.modules.workforce.models import AuditLog, Employment, OccupancyRule, HrEvent, RecruitmentRequest
from hris.modules.workflow.models import ApplicationHireConversion, JobApplication


class ConfigurationService:
    # EDIT-UNUSED-20261126: these identifiers are contracts, not ordinary user codes.
    ATS_CODES = {"RECRUITMENT_TYPE", "RECRUITMENT_SOURCE", "RECRUITMENT_STAGE", "CAMPUS_BATCH", "WORK_LOCATION"}
    ATS_BUILTINS = {
        "WORK_LOCATION": set(),
        "CAMPUS_BATCH": set(),  # 批次由专用入口维护，编号不可改。
        "RECRUITMENT_TYPE": {"CAMPUS", "SOCIAL", "REFERRAL", "INTERNAL"},
        "RECRUITMENT_SOURCE": {"PLATFORM", "WEBSITE", "WECHAT", "EMAIL"},
        "RECRUITMENT_STAGE": {"APPLIED", "SCREENING", "INTERVIEW", "OFFER", "PENDING_START"},
    }
    RESERVED_CODES = {"PERSON_LABEL_LIBRARY", "EMPLOYEE_TYPE"} | ATS_CODES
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

    async def create_dictionary(self, payload: DictionaryCreate) -> DataDictionary:
        # PEOPLE-DICT-20261201: same serialization for generic and employee-type creation.
        await self._lock_structure()
        existing = await self._session.scalar(
            select(DataDictionary).where(DataDictionary.code == payload.code)
        )
        if existing is not None:
            raise ApiError(
                status_code=409,
                code="DICTIONARY_CODE_CONFLICT",
                message="数据字典代码已存在",
            )

        dictionary = DataDictionary(
            **payload.model_dump(),
            source="manual",
            is_active=True,
        )
        try:
            async with self._session.begin_nested():
                self._session.add(dictionary)
                await self._session.flush()
        except IntegrityError as exc:
            raise ApiError(
                status_code=409,
                code="DICTIONARY_CODE_CONFLICT",
                message="数据字典代码已存在",
            ) from exc
        await self._audit(
            action="configuration.dictionary.create",
            object_type="data_dictionary",
            object_id=dictionary.id,
            reason=None,
            before={},
            after={
                "code": dictionary.code,
                "name": dictionary.name,
                "is_active": dictionary.is_active,
            },
        )
        return dictionary

    async def _lock_structure(self) -> None:
        # EDIT-UNUSED-20261126: import validation takes this lock before reference
        # reads; execution also conflicts through its ordinary table write locks.
        await self._session.execute(text("LOCK TABLE data_dictionaries, data_dictionary_items IN SHARE ROW EXCLUSIVE MODE"))

    async def update_dictionary(self, dictionary_id: UUID, payload: DictionaryUpdate) -> DataDictionary:
        await self._lock_structure()
        dictionary = await self.get_dictionary(dictionary_id)
        changes = payload.model_dump(exclude_unset=True)
        if changes.get("code", dictionary.code) != dictionary.code:
            children = await self._session.scalar(select(DataDictionaryItem.id).where(DataDictionaryItem.dictionary_id == dictionary.id).limit(1))
            imported = await self._session.scalar(select(ImportBatchRow.id).where(or_(ImportBatchRow.target_id == dictionary.id, ImportBatchRow.payload["dictionary_code"].as_string() == dictionary.code)).limit(1))
            if dictionary.source != "manual" or dictionary.code in self.RESERVED_CODES or children or imported:
                raise ApiError(status_code=409, code="DICTIONARY_IN_USE", message="系统保留、已有字典项或导入引用的字典不能改编号，可修改名称说明")
            if changes["code"] in self.RESERVED_CODES:
                raise ApiError(status_code=409, code="DICTIONARY_RESERVED", message="不能将字典改为系统保留编号")
        before = {key: getattr(dictionary, key) for key in ("code", "name", "english_name", "description")}
        try:
            async with self._session.begin_nested():
                for key, value in changes.items():
                    setattr(dictionary, key, value)
                await self._session.flush()
        except IntegrityError as exc:
            raise ApiError(status_code=409, code="DICTIONARY_CODE_CONFLICT", message="数据字典代码已存在") from exc
        await self._audit(action="configuration.dictionary.update", object_type="data_dictionary", object_id=dictionary.id,
            reason="直接编辑（系统记录）", before=before, after={key: getattr(dictionary, key) for key in before})
        await self._session.refresh(dictionary)
        return dictionary

    async def get_dictionary(self, dictionary_id: UUID) -> DataDictionary:
        dictionary = await self._session.get(DataDictionary, dictionary_id)
        if dictionary is None:
            raise ApiError(
                status_code=404,
                code="DICTIONARY_NOT_FOUND",
                message="数据字典不存在",
            )
        return dictionary

    async def list_dictionaries(
        self,
        limit: int,
        offset: int,
    ) -> tuple[list[DataDictionary], int]:
        total = await self._session.scalar(
            select(func.count()).select_from(DataDictionary)
        )
        items = list(
            (
                await self._session.scalars(
                    select(DataDictionary)
                    .order_by(DataDictionary.code)
                    .limit(limit)
                    .offset(offset)
                )
            ).all()
        )
        return items, total or 0

    async def list_items(self, dictionary_id: UUID) -> list[DataDictionaryItem]:
        await self.get_dictionary(dictionary_id)
        return list(
            (
                await self._session.scalars(
                    select(DataDictionaryItem)
                    .where(DataDictionaryItem.dictionary_id == dictionary_id)
                    .order_by(
                        DataDictionaryItem.level,
                        DataDictionaryItem.sort_order,
                        DataDictionaryItem.code,
                    )
                )
            ).all()
        )

    async def create_item(
        self,
        dictionary_id: UUID,
        payload: DictionaryItemCreate,
        *,
        campus_window: bool = False,
    ) -> DataDictionaryItem:
        # EDIT-UNUSED-20261126: lock before reading the parent's current level.
        await self._lock_structure()
        dictionary = await self.get_dictionary(dictionary_id)
        if not campus_window:
            self._require_batch_editor(dictionary)
        # PEOPLE-DICT-20261201: generic dictionary entry points share the personnel code limit.
        if dictionary.code in self.ATS_CODES and (payload.parent_item_id or len(payload.code) > 50):
            raise ApiError(status_code=422, code="ATS_ITEM_INVALID", message="招聘资料不设上级，编号限 50 位")
        if dictionary.code == "EMPLOYEE_TYPE" and len(payload.code) > 50:
            raise ApiError(status_code=422, code="EMPLOYEE_TYPE_CODE_TOO_LONG", message="员工类型编号不能超过50个字符")
        if not dictionary.is_active:
            raise ApiError(
                status_code=422,
                code="DICTIONARY_NOT_ACTIVE",
                message="数据字典未启用",
            )

        duplicate = await self._session.scalar(
            select(DataDictionaryItem).where(
                DataDictionaryItem.dictionary_id == dictionary_id,
                DataDictionaryItem.code == payload.code,
            )
        )
        if duplicate is not None:
            raise ApiError(
                status_code=409,
                code="DICTIONARY_ITEM_CODE_CONFLICT",
                message="字典项代码已存在",
            )

        level = 0
        if payload.parent_item_id is not None:
            parent = await self._valid_parent(
                dictionary_id,
                payload.parent_item_id,
            )
            level = parent.level + 1

        item = DataDictionaryItem(
            dictionary_id=dictionary_id,
            level=level,
            is_active=True,
            **payload.model_dump(),
        )
        try:
            async with self._session.begin_nested():
                self._session.add(item)
                await self._session.flush()
        except IntegrityError as exc:
            raise ApiError(
                status_code=409,
                code="DICTIONARY_ITEM_CODE_CONFLICT",
                message="字典项代码已存在",
            ) from exc
        await self._audit(
            action="configuration.item.create",
            object_type="data_dictionary_item",
            object_id=item.id,
            reason=None,
            before={},
            after=self._item_audit_payload(item),
        )
        return item

    async def update_item(
        self,
        item_id: UUID,
        payload: DictionaryItemUpdate,
    ) -> DataDictionaryItem:
        await self._lock_structure()
        item = await self._get_item(item_id)
        self._require_batch_editor(await self.get_dictionary(item.dictionary_id))
        before = self._item_audit_payload(item)
        changes = payload.model_dump(exclude_unset=True)

        if changes.get("parent_item_id") is not None:
            await self._reject_cycle(item.id, await self._valid_parent(item.dictionary_id, changes["parent_item_id"]))
        structural = any(key in changes and changes[key] != getattr(item, key) for key in ("code", "parent_item_id", "sort_order"))
        if structural:
            dictionary = await self.get_dictionary(item.dictionary_id)
            # PEOPLE-DICT-20261201: prevent generic edits from bypassing the employment field limit.
            if dictionary.code == "EMPLOYEE_TYPE" and len(changes.get("code", item.code)) > 50:
                raise ApiError(status_code=422, code="EMPLOYEE_TYPE_CODE_TOO_LONG", message="员工类型编号不能超过50个字符")
            child = await self._session.scalar(select(DataDictionaryItem.id).where(DataDictionaryItem.parent_item_id == item.id).limit(1))
            imported = await self._session.scalar(select(ImportBatchRow.id).where(or_(ImportBatchRow.target_id == item.id,
                (ImportBatchRow.payload["dictionary_code"].as_string() == dictionary.code) & or_(ImportBatchRow.payload["code"].as_string() == item.code, ImportBatchRow.payload["parent_item_code"].as_string() == item.code))).limit(1))
            if dictionary.code == "EMPLOYEE_TYPE":
                await self._check_employee_type_references(item, historical=True)
            if dictionary.code in self.ATS_CODES:
                if changes.get("parent_item_id") or len(changes.get("code", item.code)) > 50:
                    raise ApiError(status_code=422, code="ATS_ITEM_INVALID", message="招聘资料不设上级，编号限 50 位")
                if changes.get("code", item.code) != item.code:
                    if item.code in self.ATS_BUILTINS[dictionary.code]:
                        raise ApiError(status_code=409, code="ATS_CODE_RESERVED", message="内置招聘资料的编号不能修改")
                    await self._check_ats_references(dictionary.code, item.code, historical=True)
            reserved = dictionary.code not in self.ATS_CODES and (dictionary.source != "manual" or (dictionary.code in self.RESERVED_CODES and dictionary.code != "EMPLOYEE_TYPE"))
            if reserved or child or imported:
                raise ApiError(status_code=409, code="DICTIONARY_ITEM_IN_USE", message="系统保留或已引用字典项仅允许修改名称和说明，不能改编号、父级或排序")
        if "code" in changes and changes["code"] != item.code:
            duplicate = await self._session.scalar(select(DataDictionaryItem.id).where(DataDictionaryItem.dictionary_id == item.dictionary_id, DataDictionaryItem.code == changes["code"]).limit(1))
            if duplicate:
                raise ApiError(status_code=409, code="DICTIONARY_ITEM_CODE_CONFLICT", message="字典项代码已存在")

        previous_level = item.level
        if "parent_item_id" in changes:
            parent_id = changes["parent_item_id"]
            if parent_id is None:
                item.parent_item_id = None
                item.level = 0
            else:
                parent = await self._valid_parent(item.dictionary_id, parent_id)
                await self._reject_cycle(item.id, parent)
                item.parent_item_id = parent.id
                item.level = parent.level + 1

            level_delta = item.level - previous_level
            if level_delta:
                await self._shift_descendant_levels(item.id, level_delta)

        for field in ("code", "name", "english_name", "sort_order", "description"):
            if field in changes:
                setattr(item, field, changes[field])

        await self._session.flush()
        await self._session.refresh(item)
        await self._audit(
            action="configuration.item.update",
            object_type="data_dictionary_item",
            object_id=item.id,
            reason=None,
            before=before,
            after=self._item_audit_payload(item),
        )
        return item

    async def deactivate_item(
        self,
        item_id: UUID,
        reason: str,
    ) -> DataDictionaryItem:
        await self._lock_structure()
        item = await self._get_item(item_id)
        self._require_batch_editor(await self.get_dictionary(item.dictionary_id))
        if not item.is_active:
            return item
        await self._check_employee_type_references(item, historical=False)
        await self._check_ats_references((await self.get_dictionary(item.dictionary_id)).code, item.code, historical=False)
        before = self._item_audit_payload(item)
        active_child = await self._session.scalar(
            select(DataDictionaryItem.id).where(
                DataDictionaryItem.parent_item_id == item.id,
                DataDictionaryItem.is_active.is_(True),
            )
        )
        if active_child is not None:
            raise ApiError(
                status_code=409,
                code="DICTIONARY_ITEM_IN_USE",
                message="字典项仍被有效子项引用，不能停用",
            )

        item.is_active = False
        await self._session.flush()
        await self._session.refresh(item)
        await self._audit(
            action="configuration.item.deactivate",
            object_type="data_dictionary_item",
            object_id=item.id,
            reason=reason,
            before=before,
            after=self._item_audit_payload(item),
        )
        return item

    async def _check_ats_references(self, category: str, code: str, *, historical: bool) -> None:
        # 招聘与平台入口共用引用保护，不能从通用字典绕开。
        if category in {"RECRUITMENT_TYPE", "CAMPUS_BATCH"}:
            column = RecruitmentRequest.campus_batch_code if category == "CAMPUS_BATCH" else RecruitmentRequest.recruitment_type_code
            query = select(RecruitmentRequest.id).where(column == code)
            if not historical:
                query = query.where(RecruitmentRequest.status.not_in(("closed", "cancelled")))
        elif category == "WORK_LOCATION":
            from hris.modules.workforce.assignment_work_locations import people_location_referenced
            if await people_location_referenced(self._session, code, historical=historical):
                raise ApiError(status_code=409, code="WORK_LOCATION_IN_USE", message="工作地已被员工任职引用")
            query = select(RecruitmentRequest.id).where(RecruitmentRequest.work_location_codes.any(code))
            if not historical:
                query = query.where(RecruitmentRequest.status.not_in(("closed","cancelled")))
        elif category == "RECRUITMENT_STAGE":
            status = {"APPLIED": "active", "SCREENING": "screening", "INTERVIEW": "interview", "OFFER": "offer", "PENDING_START": "hired"}.get(code)
            query = select(JobApplication.id).where(JobApplication.status == status)
        else:
            return
        if await self._session.scalar(query.limit(1)):
            raise ApiError(status_code=409, code="ATS_ITEM_REFERENCED", message="招聘资料已被引用，不能改编号或禁用")

    async def _check_employee_type_references(self, item: DataDictionaryItem, *, historical: bool) -> None:
        # PEOPLE-DICT-20261201: generic dictionary UI cannot bypass employee references.
        dictionary = await self.get_dictionary(item.dictionary_id)
        if dictionary.code != "EMPLOYEE_TYPE":
            return
        today = datetime.now(ZoneInfo(get_settings().business_timezone)).date()
        queries = [select(Employment.id).where(Employment.employee_type_code == item.code),
                   select(OccupancyRule.id).where(OccupancyRule.employee_type_code == item.code),
                   select(HrEvent.id).where(HrEvent.planned_payload["employee_type_code"].as_string() == item.code),
                   select(ApplicationHireConversion.id).join(Employment, Employment.id == ApplicationHireConversion.employment_id).where(ApplicationHireConversion.employee_type_code == item.code)]
        if not historical:
            queries[0] = queries[0].where(or_(Employment.end_date.is_(None), Employment.end_date >= today))
            queries[1] = queries[1].where(or_(OccupancyRule.effective_to.is_(None), OccupancyRule.effective_to >= today))
            # PEOPLE-DICT-20261201: approved events awaiting their effective date use ready.
            queries[2] = queries[2].where(HrEvent.status.in_(["draft", "pending_approval", "ready", "approved", "scheduled", "failed"]))
            queries[3] = queries[3].where(or_(Employment.end_date.is_(None), Employment.end_date >= today))
        for query in queries:
            if await self._session.scalar(query.limit(1)):
                raise ApiError(status_code=409, code="EMPLOYEE_TYPE_IN_USE", message="员工类型已被人员、占编规则或人事流程引用，不能修改编号或排序/停用")

    async def activate_item(self, item_id: UUID) -> DataDictionaryItem:
        await self._lock_structure()
        item = await self._get_item(item_id)
        self._require_batch_editor(await self.get_dictionary(item.dictionary_id))
        dictionary = await self.get_dictionary(item.dictionary_id)
        if not dictionary.is_active:
            raise ApiError(status_code=422, code="DICTIONARY_NOT_ACTIVE", message="所属字典未启用")
        if item.is_active:
            return item
        before = self._item_audit_payload(item)
        item.is_active = True
        await self._session.flush()
        await self._session.refresh(item)
        await self._audit(action="configuration.item.activate", object_type="data_dictionary_item", object_id=item.id,
                          reason="员工类型启用", before=before, after=self._item_audit_payload(item))
        return item

    @staticmethod
    def _require_batch_editor(dictionary):
        # 批次不能从旧字典接口绕开起止日期、不可变编号和即时停投规则。
        if dictionary.code == "CAMPUS_BATCH":
            raise ApiError(status_code=409, code="ATS_BATCH_EDITOR_REQUIRED", message="请在招聘基础资料的校招批次页面维护")

    async def _get_item(self, item_id: UUID) -> DataDictionaryItem:
        item = await self._session.get(DataDictionaryItem, item_id)
        if item is None:
            raise ApiError(
                status_code=404,
                code="DICTIONARY_ITEM_NOT_FOUND",
                message="字典项不存在",
            )
        return item

    async def _valid_parent(
        self,
        dictionary_id: UUID,
        parent_item_id: UUID,
    ) -> DataDictionaryItem:
        parent = await self._session.get(DataDictionaryItem, parent_item_id)
        if (
            parent is None
            or parent.dictionary_id != dictionary_id
            or not parent.is_active
        ):
            raise ApiError(
                status_code=422,
                code="DICTIONARY_ITEM_PARENT_INVALID",
                message="父字典项不存在、未启用或不属于同一字典",
            )
        return parent

    async def _reject_cycle(
        self,
        item_id: UUID,
        parent: DataDictionaryItem,
    ) -> None:
        current: DataDictionaryItem | None = parent
        visited: set[UUID] = set()
        while current is not None:
            if current.id == item_id or current.id in visited:
                raise ApiError(
                    status_code=422,
                    code="DICTIONARY_ITEM_PARENT_INVALID",
                    message="父子关系不能形成循环",
                )
            visited.add(current.id)
            if current.parent_item_id is None:
                return
            current = await self._session.get(
                DataDictionaryItem,
                current.parent_item_id,
            )

    async def _shift_descendant_levels(
        self,
        parent_id: UUID,
        delta: int,
    ) -> None:
        pending = [parent_id]
        while pending:
            children = list(
                (
                    await self._session.scalars(
                        select(DataDictionaryItem).where(
                            DataDictionaryItem.parent_item_id.in_(pending)
                        )
                    )
                ).all()
            )
            for child in children:
                child.level += delta
            pending = [child.id for child in children]

    @staticmethod
    def _item_audit_payload(item: DataDictionaryItem) -> dict[str, object]:
        return {
            "dictionary_id": str(item.dictionary_id),
            "parent_item_id": str(item.parent_item_id) if item.parent_item_id else None,
            "code": item.code,
            "name": item.name,
            "english_name": item.english_name,
            "description": item.description,
            "sort_order": item.sort_order,
            "level": item.level,
            "is_active": item.is_active,
        }

    async def _audit(
        self,
        *,
        action: str,
        object_type: str,
        object_id: UUID,
        reason: str | None,
        before: dict[str, object],
        after: dict[str, object],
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
