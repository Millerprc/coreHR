# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import re
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from hris.core.config import get_settings
from hris.core.business_calendar import business_date
from hris.core.errors import ApiError
from hris.core.personnel_security import (
    ProtectedValue,
    SensitiveDataError,
    SensitiveValueProtector,
    mask_document_number,
    mask_email,
    mask_phone,
    mask_text,
    normalize_document_number,
    normalize_email,
    normalize_phone,
    normalize_text,
    protector_from_settings,
)
from hris.modules.platform.models import UserAccount, UserSession
from hris.modules.workforce.models import (
    AuditLog,
    EducationRecord,
    FamilyMember,
    Person,
    PersonAddress,
    PersonContact,
    PersonDocument,
    WorkExperience,
    ProjectExperience,
)
from hris.modules.workforce.personnel_schemas import (
    EducationRecordCreate,
    EducationRecordUpdate,
    EmergencyContactCreate,
    FamilyMemberCreate,
    FamilyMemberUpdate,
    PersonAddressCreate,
    PersonAddressUpdate,
    PersonContactCreate,
    PersonContactUpdate,
    PersonalContactFieldWrite,
    PersonalContactKind,
    PersonDocumentCreate,
    PersonDocumentUpdate,
    SensitiveRecordExpire,
    WorkExperienceCreate,
    WorkExperienceUpdate,
    ProjectExperienceCreate,
    ProjectExperienceUpdate,
)


class PersonnelService:
    def __init__(self, session: AsyncSession, *, actor_id: UUID, trace_id: str) -> None:
        self._session = session
        self._actor_id = actor_id
        self._trace_id = trace_id

    def _protector(self) -> SensitiveValueProtector:
        try:
            return protector_from_settings(get_settings())
        except SensitiveDataError:
            raise ApiError(
                status_code=503,
                code="PERSONNEL_SENSITIVE_KEY_UNAVAILABLE",
                message="人员敏感字段密钥未就绪，已拒绝本次操作",
            ) from None

    async def _person(self, person_id: UUID) -> Person:
        person = await self._session.get(Person, person_id)
        if person is None:
            raise ApiError(status_code=404, code="PERSON_NOT_FOUND", message="人员不存在")
        return person

    @staticmethod
    def _record_model(record_type: str) -> type[Any]:
        model = {
            "document": PersonDocument,
            "contact": PersonContact,
            "address": PersonAddress,
            "education": EducationRecord,
            "work_experience": WorkExperience,
            "project_experience": ProjectExperience,
            "family_member": FamilyMember,
        }.get(record_type)
        if model is None:
            raise ApiError(status_code=422, code="SENSITIVE_RECORD_TYPE_UNSUPPORTED", message="不支持该档案类型")
        return model

    async def _lock_contact_owner(self, person_id: UUID) -> None:
        # 先锁人员再锁联系方式。固定字段与旧的新增、更正、失效入口都须遵守同一顺序。
        if await self._session.scalar(select(Person.id).where(Person.id == person_id).with_for_update()) is None:
            raise ApiError(status_code=404, code="PERSON_NOT_FOUND", message="人员不存在")

    async def _record(self, person_id: UUID, record_type: str, record_id: UUID, *, for_edit: bool = False) -> Any:
        editing_contact = for_edit and record_type == "contact"
        if editing_contact:
            await self._lock_contact_owner(person_id)
        else:
            await self._person(person_id)
        record = await self._session.get(self._record_model(record_type), record_id, with_for_update=True,
                                         populate_existing=editing_contact)
        if record is None or record.person_id != person_id:
            raise ApiError(status_code=404, code="SENSITIVE_RECORD_NOT_FOUND", message="敏感记录不存在")
        return record

    def _audit(
        self,
        *,
        action: str,
        object_type: str,
        object_id: UUID,
        person_id: UUID,
        reason: str,
        fields: list[str],
        masked_values: dict[str, str] | None = None,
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
                before_payload={},
                after_payload={
                    "person_id": str(person_id),
                    "fields": fields,
                    "masked_values": masked_values or {},
                },
                source="api",
            )
        )

    @staticmethod
    def _protected_columns(value: ProtectedValue, prefix: str) -> dict[str, Any]:
        return {
            f"{prefix}_key_version": value.key_version,
            f"{prefix}_nonce": value.nonce,
            f"{prefix}_ciphertext": value.ciphertext,
        }

    @staticmethod
    def _ensure_period(record: Any, changes: dict[str, Any]) -> None:
        effective_from = changes.get("effective_from", record.effective_from)
        effective_to = changes.get("effective_to", record.effective_to)
        if effective_to is not None and effective_to < effective_from:
            raise ApiError(status_code=422, code="EFFECTIVE_PERIOD_INVALID", message="失效日期不能早于生效日期")

    def _protect_changed(
        self,
        *,
        record: Any,
        changes: dict[str, Any],
        field: str,
        security_field_code: str,
        normalizer: Any,
        masker: Any,
        include_digest: bool = False,
        allow_clear: bool = False,
    ) -> str | None:
        if field not in changes:
            return None
        raw_value = changes.pop(field)
        if raw_value is None:
            if not allow_clear:
                raise ApiError(status_code=422, code="SENSITIVE_FIELD_REQUIRED", message="受保护字段不能为空")
            for suffix in ("key_version", "nonce", "ciphertext"):
                setattr(record, f"{field}_{suffix}", None)
            setattr(record, f"masked_{field}", None)
            if include_digest:
                setattr(record, f"{field}_digest", None)
            return None
        protected = self._protector().protect(
            raw_value,
            field_code=security_field_code,
            record_id=record.id,
            normalizer=normalizer,
            masker=masker,
        )
        for column, value in self._protected_columns(protected, field).items():
            setattr(record, column, value)
        setattr(record, f"masked_{field}", protected.masked_value)
        if include_digest:
            setattr(record, f"{field}_digest", protected.search_digest)
        return protected.masked_value

    async def _ensure_primary_available(
        self,
        model: type[PersonDocument] | type[PersonContact],
        *,
        person_id: UUID,
        effective_from: Any,
        effective_to: Any,
        extra_filters: list[Any],
        error_code: str,
    ) -> None:
        filters = [model.person_id == person_id, model.is_primary.is_(True), *extra_filters]
        if effective_to is not None:
            filters.append(model.effective_from <= effective_to)
        filters.append(or_(model.effective_to.is_(None), model.effective_to >= effective_from))
        if await self._session.scalar(select(model.id).where(*filters).limit(1)) is not None:
            raise ApiError(status_code=409, code=error_code, message="同一有效期间只能有一条主要记录")

    async def create_document(
        self, person_id: UUID, payload: PersonDocumentCreate
    ) -> PersonDocument:
        await self._person(person_id)
        if payload.is_primary:
            await self._ensure_primary_available(
                PersonDocument,
                person_id=person_id,
                effective_from=payload.effective_from,
                effective_to=payload.effective_to,
                extra_filters=[],
                error_code="PRIMARY_DOCUMENT_PERIOD_OVERLAP",
            )
        record_id = uuid4()
        protected = self._protector().protect(
            payload.document_number,
            field_code="document_number",
            record_id=record_id,
            normalizer=normalize_document_number,
            masker=mask_document_number,
        )
        duplicate = await self._session.scalar(
            select(PersonDocument.id).where(
                PersonDocument.person_id == person_id,
                PersonDocument.document_type_code == payload.document_type_code,
                PersonDocument.issuing_country_code == payload.issuing_country_code,
                PersonDocument.document_number_digest == protected.search_digest,
            )
        )
        if duplicate is not None:
            raise ApiError(status_code=409, code="PERSON_DOCUMENT_EXISTS", message="该人员证件已存在")
        record = PersonDocument(
            id=record_id,
            person_id=person_id,
            **payload.model_dump(exclude={"document_number", "change_reason"}),
            **self._protected_columns(protected, "document_number"),
            masked_document_number=protected.masked_value,
            document_number_digest=protected.search_digest,
        )
        self._session.add(record)
        await self._session.flush()
        await self._session.refresh(record)
        self._audit(
            action="create",
            object_type="person_document",
            object_id=record.id,
            person_id=person_id,
            reason=payload.change_reason,
            fields=["document_number"],
            masked_values={"document_number": record.masked_document_number},
        )
        return record

    async def list_documents(self, person_id: UUID) -> list[PersonDocument]:
        await self._person(person_id)
        return list(
            (
                await self._session.scalars(
                    select(PersonDocument)
                    .where(PersonDocument.person_id == person_id)
                    .order_by(PersonDocument.is_primary.desc(), PersonDocument.effective_from.desc())
                )
            ).all()
        )

    async def create_contact(
        self, person_id: UUID, payload: PersonContactCreate
    ) -> PersonContact:
        await self._lock_contact_owner(person_id)
        if payload.is_primary:
            await self._ensure_primary_available(
                PersonContact,
                person_id=person_id,
                effective_from=payload.effective_from,
                effective_to=payload.effective_to,
                extra_filters=[PersonContact.contact_type == payload.contact_type],
                error_code="PRIMARY_CONTACT_PERIOD_OVERLAP",
            )
        normalizer = normalize_email if payload.contact_type.endswith("email") else normalize_phone
        masker = mask_email if payload.contact_type.endswith("email") else mask_phone
        record_id = uuid4()
        protected = self._protector().protect(
            payload.contact_value,
            field_code=payload.contact_type,
            record_id=record_id,
            normalizer=normalizer,
            masker=masker,
        )
        record = PersonContact(
            id=record_id,
            person_id=person_id,
            **payload.model_dump(exclude={"contact_value", "change_reason"}),
            **self._protected_columns(protected, "contact_value"),
            masked_contact_value=protected.masked_value,
            contact_value_digest=protected.search_digest,
        )
        self._session.add(record)
        await self._session.flush()
        self._audit(
            action="create",
            object_type="person_contact",
            object_id=record.id,
            person_id=person_id,
            reason=payload.change_reason,
            fields=["contact_value"],
            masked_values={"contact_value": record.masked_contact_value},
        )
        return record

    async def set_personal_contact_field(
        self, person_id: UUID, kind: PersonalContactKind, payload: PersonalContactFieldWrite,
    ) -> None:
        # 固定字段从今天起更正；同一人员的写入串行，即使首次填写时没有联系方式行可锁。
        await self._lock_contact_owner(person_id)
        day = business_date()
        scope = (PersonContact.person_id == person_id, PersonContact.contact_type == kind)
        active = (await self._session.scalars(select(PersonContact).where(
            *scope, PersonContact.effective_from <= day,
            or_(PersonContact.effective_to.is_(None), PersonContact.effective_to >= day),
        ).with_for_update().execution_options(populate_existing=True))).all()
        choices = [row for row in active if row.is_primary] or active
        if len(choices) > 1 or (payload.value is None and len(active) > 1):
            raise ApiError(status_code=409, code="PERSONAL_CONTACT_AMBIGUOUS",
                           message="有多条当前有效联系方式，请先整理同类型记录")
        current = choices[0] if choices else None
        if (current.id if current else None) != payload.expected_id:
            raise ApiError(status_code=409, code="PERSONAL_CONTACT_STALE", message="联系方式已更新，请刷新后重试")
        end = current.effective_to if current else None
        value = payload.value.strip() if payload.value is not None else None
        if value is not None:
            normalizer = normalize_email if kind == "personal_email" else normalize_phone
            if kind == "personal_phone":
                if not re.fullmatch(r"\+?[0-9 ()-]+", value) or not 7 <= len(normalize_phone(value).lstrip("+")) <= 15:
                    raise ApiError(status_code=422, code="PERSONAL_PHONE_INVALID", message="手机号须包含7至15位数字")
                value = normalize_phone(value)
            elif not re.fullmatch(r"[^@\s]+@[^@\s.]+(?:\.[^@\s.]+)+", value):
                raise ApiError(status_code=422, code="PERSONAL_EMAIL_INVALID", message="请输入有效的个人邮箱")
            digest = self._protector().digest(value, field_code=kind, normalizer=normalizer)
            if current and current.contact_value_digest == digest:
                return
            if any(row.contact_value_digest == digest for row in active):
                raise ApiError(status_code=409, code="PERSONAL_CONTACT_DUPLICATE", message="该值已是当前的备选联系方式")
            # 不让现在的填写覆盖以后排定的记录（包括旧系统导入的非主记录）。
            next_start = await self._session.scalar(select(PersonContact.effective_from).where(
                *scope, PersonContact.effective_from > day).order_by(PersonContact.effective_from).limit(1))
            if next_start and (end is None or end >= next_start):
                end = next_start - timedelta(days=1)
        elif not current:
            return

        if current:
            # 结束日当天仍有效：以昨天结束历史段。同日更正没有历史日期可保留，操作仍入审计。
            self._audit(action="expire", object_type="person_contact", object_id=current.id, person_id=person_id,
                        reason="更正个人联系方式", fields=["effective_to"],
                        masked_values={"contact_value": current.masked_contact_value})
            if current.effective_from == day:
                await self._session.delete(current)
            else:
                current.effective_to = day - timedelta(days=1)
            await self._session.flush()
        if value is not None:
            await self.create_contact(person_id, PersonContactCreate(
                contact_type=kind, contact_value=value, effective_from=day, effective_to=end,
                is_primary=True, change_reason="填写或更正个人联系方式"))
        if kind == "personal_phone" and current:
            # 更正档案不换绑登录账号；同时撤销该人员的演示会话，避免旧令牌在号码恢复后复活。
            demo_users = select(UserAccount.id).where(UserAccount.person_id == person_id,
                                                      UserAccount.demo_phone_digest.is_not(None))
            await self._session.execute(update(UserSession).where(
                UserSession.user_id.in_(demo_users), UserSession.revoked_at.is_(None)
            ).values(revoked_at=datetime.now(UTC)))

    async def list_contacts(self, person_id: UUID) -> list[PersonContact]:
        await self._person(person_id)
        return list(
            (
                await self._session.scalars(
                    select(PersonContact)
                    .where(PersonContact.person_id == person_id)
                    .order_by(PersonContact.contact_type, PersonContact.effective_from.desc())
                )
            ).all()
        )

    async def create_address(
        self, person_id: UUID, payload: PersonAddressCreate
    ) -> PersonAddress:
        await self._person(person_id)
        record_id = uuid4()
        protected = self._protector().protect(
            payload.address_detail,
            field_code="address_detail",
            record_id=record_id,
            normalizer=normalize_text,
            masker=mask_text,
        )
        record = PersonAddress(
            id=record_id,
            person_id=person_id,
            **payload.model_dump(exclude={"address_detail", "change_reason"}),
            **self._protected_columns(protected, "address_detail"),
            masked_address_detail=protected.masked_value,
        )
        self._session.add(record)
        await self._session.flush()
        self._audit(
            action="create",
            object_type="person_address",
            object_id=record.id,
            person_id=person_id,
            reason=payload.change_reason,
            fields=["address_detail"],
            masked_values={"address_detail": record.masked_address_detail},
        )
        return record

    async def list_addresses(self, person_id: UUID) -> list[PersonAddress]:
        await self._person(person_id)
        return list(
            (
                await self._session.scalars(
                    select(PersonAddress)
                    .where(PersonAddress.person_id == person_id)
                    .order_by(PersonAddress.address_type, PersonAddress.effective_from.desc())
                )
            ).all()
        )

    async def create_emergency_contact(
        self, person_id: UUID, payload: EmergencyContactCreate
    ) -> FamilyMember:
        # 紧急联系人只标记本人的家庭成员，不复制、不通过姓名自动认领旧独立档案。
        record = await self._record(person_id, "family_member", payload.family_member_id)
        day = business_date()
        if record.effective_from > day or (record.effective_to is not None and record.effective_to < day):
            raise ApiError(status_code=422, code="FAMILY_MEMBER_NOT_EFFECTIVE", message="请选择当前有效的家庭成员")
        if record.is_emergency_contact:
            return record
        return await self.update_record(person_id=person_id, record_type="family_member", record_id=record.id,
            payload=FamilyMemberUpdate(is_emergency_contact=True, change_reason=payload.change_reason))

    async def list_emergency_contacts(self, person_id: UUID) -> list[FamilyMember]:
        await self._person(person_id)
        day = business_date()
        return list(
            (
                await self._session.scalars(
                    select(FamilyMember)
                    .where(FamilyMember.person_id == person_id, FamilyMember.is_emergency_contact.is_(True),
                           FamilyMember.effective_from <= day, or_(FamilyMember.effective_to.is_(None),
                                                                  FamilyMember.effective_to >= day))
                    .order_by(FamilyMember.effective_from.desc(), FamilyMember.id)
                )
            ).all()
        )

    async def create_education_record(
        self, person_id: UUID, payload: EducationRecordCreate
    ) -> EducationRecord:
        await self._person(person_id)
        record_id = uuid4()
        protector = self._protector()
        institution = protector.protect(
            payload.institution_name,
            field_code="education_institution_name",
            record_id=record_id,
            normalizer=normalize_text,
            masker=mask_text,
        )
        major = (
            protector.protect(
                payload.major_name,
                field_code="education_major_name",
                record_id=record_id,
                normalizer=normalize_text,
                masker=mask_text,
            )
            if payload.major_name
            else None
        )
        record = EducationRecord(
            id=record_id,
            person_id=person_id,
            **payload.model_dump(exclude={"institution_name", "major_name", "education_description", "change_reason"}),
            **self._protected_columns(institution, "institution_name"),
            **(self._protected_columns(major, "major_name") if major else {}),
            masked_institution_name=institution.masked_value,
            masked_major_name=major.masked_value if major else None,
        )
        self._set_resume_field(record, "education_description", payload.education_description)
        self._session.add(record)
        await self._session.flush()
        fields = ["institution_name", "education_description"] + (["major_name"] if major else [])
        masked_values = {"institution_name": record.masked_institution_name, "education_description": "***"}
        if record.masked_major_name:
            masked_values["major_name"] = record.masked_major_name
        self._audit(
            action="create",
            object_type="education_record",
            object_id=record.id,
            person_id=person_id,
            reason=payload.change_reason,
            fields=fields,
            masked_values=masked_values,
        )
        return record

    async def list_education_records(self, person_id: UUID) -> list[EducationRecord]:
        await self._person(person_id)
        return list(
            (
                await self._session.scalars(
                    select(EducationRecord)
                    .where(EducationRecord.person_id == person_id)
                    .order_by(EducationRecord.study_start_date.desc())
                )
            ).all()
        )

    async def create_work_experience(
        self, person_id: UUID, payload: WorkExperienceCreate
    ) -> WorkExperience:
        await self._person(person_id)
        record_id = uuid4()
        protector = self._protector()
        employer = protector.protect(
            payload.employer_name,
            field_code="work_employer_name",
            record_id=record_id,
            normalizer=normalize_text,
            masker=mask_text,
        )
        job_title = (
            protector.protect(
                payload.job_title,
                field_code="work_job_title",
                record_id=record_id,
                normalizer=normalize_text,
                masker=mask_text,
            )
            if payload.job_title
            else None
        )
        record = WorkExperience(
            id=record_id,
            person_id=person_id,
            **payload.model_dump(exclude={"employer_name", "job_title", "job_description", "change_reason"}),
            **self._protected_columns(employer, "employer_name"),
            **(self._protected_columns(job_title, "job_title") if job_title else {}),
            masked_employer_name=employer.masked_value,
            masked_job_title=job_title.masked_value if job_title else None,
        )
        self._set_resume_field(record, "job_description", payload.job_description)
        self._session.add(record)
        await self._session.flush()
        fields = ["employer_name", "job_description"] + (["job_title"] if job_title else [])
        masked_values = {"employer_name": record.masked_employer_name, "job_description": "***"}
        if record.masked_job_title:
            masked_values["job_title"] = record.masked_job_title
        self._audit(
            action="create",
            object_type="work_experience",
            object_id=record.id,
            person_id=person_id,
            reason=payload.change_reason,
            fields=fields,
            masked_values=masked_values,
        )
        return record

    def _set_resume_field(self, record: Any, field: str, value: str) -> None:
        # PEOPLE-RESUME-20261201: descriptions stay encrypted; masks reveal no prose.
        if not value or not value.strip() or len(value) > 3000:
            raise ApiError(status_code=422, code="RESUME_FIELD_INVALID", message="履历内容不能为空且不能超过3000字")
        protected = self._protector().protect(value, field_code=field, record_id=record.id,
            normalizer=normalize_text, masker=lambda _value: "***")
        for key, data in self._protected_columns(protected, field).items():
            setattr(record, key, data)
        setattr(record, f"masked_{field}", protected.masked_value)

    async def create_project_experience(self, person_id: UUID, payload: ProjectExperienceCreate) -> ProjectExperience:
        await self._person(person_id)
        record = ProjectExperience(id=uuid4(), person_id=person_id,
            **payload.model_dump(exclude={"project_name", "project_responsibilities", "change_reason"}))
        self._set_resume_field(record, "project_name", payload.project_name)
        self._set_resume_field(record, "project_responsibilities", payload.project_responsibilities)
        self._session.add(record)
        await self._session.flush()
        self._audit(action="create", object_type="project_experience", object_id=record.id,
            person_id=person_id, reason=payload.change_reason, fields=["project_name", "project_responsibilities"])
        return record

    async def list_project_experiences(self, person_id: UUID) -> list[ProjectExperience]:
        await self._person(person_id)
        return list((await self._session.scalars(select(ProjectExperience).where(
            ProjectExperience.person_id == person_id).order_by(ProjectExperience.project_start_date.desc()))).all())

    async def list_work_experiences(self, person_id: UUID) -> list[WorkExperience]:
        await self._person(person_id)
        return list(
            (
                await self._session.scalars(
                    select(WorkExperience)
                    .where(WorkExperience.person_id == person_id)
                    .order_by(WorkExperience.work_start_date.desc())
                )
            ).all()
        )

    async def create_family_member(
        self, person_id: UUID, payload: FamilyMemberCreate
    ) -> FamilyMember:
        await self._person(person_id)
        record_id = uuid4()
        name = self._protector().protect(
            payload.name,
            field_code="family_member_name",
            record_id=record_id,
            normalizer=normalize_text,
            masker=mask_text,
        )
        record = FamilyMember(
            id=record_id,
            person_id=person_id,
            **payload.model_dump(exclude={"name", "phone", "occupation", "notes", "change_reason"}),
            **self._protected_columns(name, "name"),
            masked_name=name.masked_value,
        )
        # PEOPLE-FAMILY-20261201: optional fields use the existing protected-field path.
        values = payload.model_dump(include={"phone", "occupation", "notes"})
        masked_values = {"name": record.masked_name}
        for field in ("phone", "occupation", "notes"):
            masked = self._protect_changed(record=record, changes=values, field=field,
                security_field_code=f"family_member_{field}", normalizer=normalize_text,
                masker=lambda _value: "***", allow_clear=True)
            if masked is not None:
                masked_values[field] = masked
        self._session.add(record)
        await self._session.flush()
        self._audit(
            action="create",
            object_type="family_member",
            object_id=record.id,
            person_id=person_id,
            reason=payload.change_reason,
            fields=["name", "phone", "occupation", "notes", "is_emergency_contact"],
            masked_values=masked_values,
        )
        return record

    async def list_family_members(self, person_id: UUID) -> list[FamilyMember]:
        await self._person(person_id)
        return list(
            (
                await self._session.scalars(
                    select(FamilyMember)
                    .where(FamilyMember.person_id == person_id)
                    .order_by(FamilyMember.effective_from.desc())
                )
            ).all()
        )

    async def update_record(
        self,
        *,
        person_id: UUID,
        record_type: str,
        record_id: UUID,
        payload: (
            PersonDocumentUpdate
            | PersonContactUpdate
            | PersonAddressUpdate
            | EducationRecordUpdate
            | WorkExperienceUpdate
            | ProjectExperienceUpdate
            | FamilyMemberUpdate
        ),
    ) -> Any:
        record = await self._record(person_id, record_type, record_id, for_edit=True)
        changes = payload.model_dump(exclude={"change_reason"}, exclude_unset=True)
        if not changes:
            raise ApiError(status_code=422, code="SENSITIVE_RECORD_CHANGE_EMPTY", message="没有可保存的档案变更")
        self._ensure_period(record, changes)
        # PEOPLE-RESUME-20261201: validate the merged period before mutating ORM state.
        period_prefix = {"education": "study", "work_experience": "work", "project_experience": "project"}.get(record_type)
        if period_prefix:
            start = changes.get(f"{period_prefix}_start_date", getattr(record, f"{period_prefix}_start_date"))
            end = changes.get(f"{period_prefix}_end_date", getattr(record, f"{period_prefix}_end_date"))
            if start is None or (end is not None and end < start):
                raise ApiError(status_code=422, code="RESUME_PERIOD_INVALID", message="开始日期不能为空，结束日期不能早于开始日期")
        field_codes = sorted(changes)
        masked_values: dict[str, str] = {}
        required_fields = {
            "document": {"document_type_code", "issuing_country_code", "is_primary", "verification_status", "effective_from"},
            "contact": {"contact_type", "is_primary", "effective_from"},
            "address": {"address_type", "country_code", "effective_from"},
            "education": {"education_level_code", "study_start_date", "effective_from"},
            "work_experience": {"work_start_date", "effective_from"},
            "project_experience": {"project_start_date", "effective_from"},
            "family_member": {"relationship_code", "effective_from", "is_emergency_contact"},
        }[record_type]
        if any(changes.get(field) is None for field in required_fields if field in changes):
            raise ApiError(status_code=422, code="SENSITIVE_RECORD_FIELD_REQUIRED", message="档案必填字段不能为空")

        # PEOPLE-RESUME-20261201: omitted fields leave legacy NULL values intact.
        for field in {"education": ("education_description",), "work_experience": ("job_description",),
            "project_experience": ("project_name", "project_responsibilities")}.get(record_type, ()):
            if field in changes:
                self._set_resume_field(record, field, changes.pop(field))
                masked_values[field] = "***"
        if record_type == "document":
            candidate_primary = changes.get("is_primary", record.is_primary)
            if candidate_primary:
                await self._ensure_primary_available(
                    PersonDocument,
                    person_id=person_id,
                    effective_from=changes.get("effective_from", record.effective_from),
                    effective_to=changes.get("effective_to", record.effective_to),
                    extra_filters=[PersonDocument.id != record.id],
                    error_code="PRIMARY_DOCUMENT_PERIOD_OVERLAP",
                )
            masked = self._protect_changed(
                record=record,
                changes=changes,
                field="document_number",
                security_field_code="document_number",
                normalizer=normalize_document_number,
                masker=mask_document_number,
                include_digest=True,
            )
            if masked is not None:
                masked_values["document_number"] = masked
            duplicate = await self._session.scalar(
                select(PersonDocument.id).where(
                    PersonDocument.person_id == person_id,
                    PersonDocument.document_type_code == changes.get("document_type_code", record.document_type_code),
                    PersonDocument.issuing_country_code == changes.get("issuing_country_code", record.issuing_country_code),
                    PersonDocument.document_number_digest == record.document_number_digest,
                    PersonDocument.id != record.id,
                )
            )
            if duplicate is not None:
                raise ApiError(status_code=409, code="PERSON_DOCUMENT_EXISTS", message="该人员证件已存在")
        elif record_type == "contact":
            candidate_type = changes.get("contact_type", record.contact_type)
            if candidate_type != record.contact_type and "contact_value" not in changes:
                raise ApiError(status_code=422, code="CONTACT_VALUE_REQUIRED", message="更改联系方式类型时必须重新输入联系方式")
            candidate_primary = changes.get("is_primary", record.is_primary)
            if candidate_primary:
                await self._ensure_primary_available(
                    PersonContact,
                    person_id=person_id,
                    effective_from=changes.get("effective_from", record.effective_from),
                    effective_to=changes.get("effective_to", record.effective_to),
                    extra_filters=[
                        PersonContact.contact_type == candidate_type,
                        PersonContact.id != record.id,
                    ],
                    error_code="PRIMARY_CONTACT_PERIOD_OVERLAP",
                )
            normalizer = normalize_email if candidate_type.endswith("email") else normalize_phone
            masker = mask_email if candidate_type.endswith("email") else mask_phone
            masked = self._protect_changed(
                record=record,
                changes=changes,
                field="contact_value",
                security_field_code=candidate_type,
                normalizer=normalizer,
                masker=masker,
                include_digest=True,
            )
            if masked is not None:
                masked_values["contact_value"] = masked
            duplicate = await self._session.scalar(
                select(PersonContact.id).where(
                    PersonContact.person_id == person_id,
                    PersonContact.contact_type == candidate_type,
                    PersonContact.contact_value_digest == record.contact_value_digest,
                    PersonContact.effective_from == changes.get("effective_from", record.effective_from),
                    PersonContact.id != record.id,
                )
            )
            if duplicate is not None:
                raise ApiError(status_code=409, code="PERSON_CONTACT_EXISTS", message="该联系方式已存在")
        elif record_type == "address":
            masked = self._protect_changed(
                record=record,
                changes=changes,
                field="address_detail",
                security_field_code="address_detail",
                normalizer=normalize_text,
                masker=mask_text,
            )
            if masked is not None:
                masked_values["address_detail"] = masked
        elif record_type == "education":
            for field, code in (
                ("institution_name", "education_institution_name"),
                ("major_name", "education_major_name"),
            ):
                masked = self._protect_changed(
                    record=record,
                    changes=changes,
                    field=field,
                    security_field_code=code,
                    normalizer=normalize_text,
                    masker=mask_text,
                    allow_clear=False,
                )
                if masked is not None:
                    masked_values[field] = masked
        elif record_type == "work_experience":
            for field, code in (
                ("employer_name", "work_employer_name"),
                ("job_title", "work_job_title"),
            ):
                masked = self._protect_changed(
                    record=record,
                    changes=changes,
                    field=field,
                    security_field_code=code,
                    normalizer=normalize_text,
                    masker=mask_text,
                    allow_clear=False,
                )
                if masked is not None:
                    masked_values[field] = masked
        elif record_type == "family_member":
            for field in ("phone", "occupation", "notes"):
                masked_optional = self._protect_changed(record=record, changes=changes, field=field,
                    security_field_code=f"family_member_{field}", normalizer=normalize_text,
                    masker=lambda _value: "***", allow_clear=True)
                if masked_optional is not None:
                    masked_values[field] = masked_optional
            masked = self._protect_changed(
                record=record,
                changes=changes,
                field="name",
                security_field_code="family_member_name",
                normalizer=normalize_text,
                masker=mask_text,
            )
            if masked is not None:
                masked_values["name"] = masked

        for field, value in changes.items():
            setattr(record, field, value)
        if isinstance(record, EducationRecord):
            if record.study_end_date is not None and record.study_end_date < record.study_start_date:
                raise ApiError(status_code=422, code="STUDY_PERIOD_INVALID", message="毕业日期不能早于入学日期")
        if isinstance(record, WorkExperience):
            if record.work_end_date is not None and record.work_end_date < record.work_start_date:
                raise ApiError(status_code=422, code="WORK_PERIOD_INVALID", message="结束日期不能早于开始日期")
        if isinstance(record, ProjectExperience):
            if record.project_end_date is not None and record.project_end_date < record.project_start_date:
                raise ApiError(status_code=422, code="PROJECT_PERIOD_INVALID", message="项目结束日期不能早于开始日期")
        if isinstance(record, PersonDocument):
            if (
                record.issue_date is not None
                and record.expiry_date is not None
                and record.expiry_date < record.issue_date
            ):
                raise ApiError(status_code=422, code="DOCUMENT_PERIOD_INVALID", message="证件到期日期不能早于签发日期")
        await self._session.flush()
        await self._session.refresh(record)
        self._audit(
            action="correct",
            object_type=f"person_{record_type}",
            object_id=record.id,
            person_id=person_id,
            reason=payload.change_reason,
            fields=field_codes,
            masked_values=masked_values,
        )
        return record

    async def expire_record(
        self,
        *,
        person_id: UUID,
        record_type: str,
        record_id: UUID,
        payload: SensitiveRecordExpire,
    ) -> Any:
        record = await self._record(person_id, record_type, record_id, for_edit=True)
        if payload.effective_to < record.effective_from:
            raise ApiError(status_code=422, code="EFFECTIVE_PERIOD_INVALID", message="失效日期不能早于生效日期")
        if record.effective_to is not None and record.effective_to <= payload.effective_to:
            raise ApiError(status_code=409, code="SENSITIVE_RECORD_ALREADY_EXPIRED", message="档案记录已在该日期或更早失效")
        record.effective_to = payload.effective_to
        await self._session.flush()
        await self._session.refresh(record)
        self._audit(
            action="expire",
            object_type=f"person_{record_type}",
            object_id=record.id,
            person_id=person_id,
            reason=payload.reason,
            fields=["effective_to"],
        )
        return record

    async def reveal(
        self,
        *,
        person_id: UUID,
        record_type: str,
        record_id: UUID,
        field_code: str,
        reason: str,
    ) -> str:
        await self._person(person_id)
        model_fields: dict[str, tuple[type[Any], dict[str, tuple[str, str]]]] = {
            "document": (
                PersonDocument,
                {"document_number": ("document_number", "document_number")},
            ),
            "contact": (
                PersonContact,
                {"contact_value": ("contact_value", "dynamic_contact")},
            ),
            "address": (
                PersonAddress,
                {"address_detail": ("address_detail", "address_detail")},
            ),
            "education": (
                EducationRecord,
                {
                    "institution_name": (
                        "institution_name",
                        "education_institution_name",
                    ),
                    "major_name": ("major_name", "education_major_name"),
                    "education_description": ("education_description", "education_description"),
                },
            ),
            "work_experience": (
                WorkExperience,
                {
                    "employer_name": ("employer_name", "work_employer_name"),
                    "job_title": ("job_title", "work_job_title"),
                    "job_description": ("job_description", "job_description"),
                },
            ),
            "project_experience": (ProjectExperience, {"project_name": ("project_name", "project_name"),
                "project_responsibilities": ("project_responsibilities", "project_responsibilities")}),
            "family_member": (
                FamilyMember,
                {"name": ("name", "family_member_name"),
                 "phone": ("phone", "family_member_phone"),
                 "occupation": ("occupation", "family_member_occupation"),
                 "notes": ("notes", "family_member_notes")},
            ),
        }
        model_config = model_fields.get(record_type)
        if model_config is None or field_code not in model_config[1]:
            raise ApiError(status_code=422, code="SENSITIVE_FIELD_UNSUPPORTED", message="不支持读取该敏感字段")
        _model, field_map = model_config
        record = await self._record(person_id, record_type, record_id)
        prefix, security_field_code = field_map[field_code]
        if security_field_code == "dynamic_contact":
            security_field_code = record.contact_type
        key_version = getattr(record, f"{prefix}_key_version")
        nonce = getattr(record, f"{prefix}_nonce")
        ciphertext = getattr(record, f"{prefix}_ciphertext")
        if key_version is None or nonce is None or ciphertext is None:
            raise ApiError(status_code=409, code="SENSITIVE_FIELD_EMPTY", message="该敏感字段没有可读取的值")
        protected = ProtectedValue(
            key_version=key_version,
            nonce=nonce,
            ciphertext=ciphertext,
            masked_value=getattr(record, f"masked_{prefix}"),
            search_digest=getattr(record, f"{prefix}_digest", ""),
        )
        try:
            value = self._protector().reveal(
                protected,
                field_code=security_field_code,
                record_id=record_id,
            )
        except SensitiveDataError:
            raise ApiError(
                status_code=503,
                code="PERSONNEL_SENSITIVE_VALUE_UNAVAILABLE",
                message="敏感字段认证失败，已拒绝读取",
            ) from None
        self._audit(
            action="reveal",
            object_type=f"person_{record_type}",
            object_id=record_id,
            person_id=person_id,
            reason=reason,
            fields=[field_code],
        )
        return value
