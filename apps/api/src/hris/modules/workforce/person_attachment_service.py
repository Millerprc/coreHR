# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

# Requirement: PEOPLE-RESUME-20261201 — 附件内容和审计共事务，仅本机持久化。
import base64
import io
import re
import unicodedata
import zipfile
from pathlib import PurePosixPath
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import undefer

from hris.core.config import get_settings
from hris.core.errors import ApiError
from hris.core.personnel_security import ProtectedValue, SensitiveDataError, protector_from_settings
from hris.modules.platform.audit_service import record_audit_event
from hris.modules.workforce.models import Person
from hris.modules.workforce.person_attachment_models import PersonAttachment

MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
TYPES = {".pdf": "application/pdf", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", ".txt": "text/plain", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}


def invalid_file() -> ApiError:
    return ApiError(status_code=422, code="ATTACHMENT_INVALID", message="附件格式或文件名无效，仅支持PDF、DOCX、TXT、JPG和PNG")


def validate_metadata(filename: str, content_type: str) -> str:
    if not filename or len(filename) > 255 or filename != filename.strip() or any(c in filename for c in '/\\:') or any(unicodedata.category(c).startswith('C') for c in filename):
        raise invalid_file()
    extension = PurePosixPath(filename).suffix.lower()
    if TYPES.get(extension) != content_type:
        raise invalid_file()
    return extension


def validate_content(content: bytes, extension: str) -> None:
    valid = False
    if extension == ".pdf":
        valid = content.startswith(b"%PDF-") and b"%%EOF" in content[-1024:]
    elif extension in (".jpg", ".jpeg"):
        valid = content.startswith(b"\xff\xd8\xff") and content.endswith(b"\xff\xd9")
    elif extension == ".png":
        valid = content.startswith(b"\x89PNG\r\n\x1a\n") and content.endswith(b"IEND\xaeB`\x82")
    elif extension == ".txt":
        try:
            value = content.decode("utf-8-sig")
            valid = bool(value.strip()) and not any(unicodedata.category(c) == 'Cc' and c not in '\n\r\t' for c in value) and not re.search(r"<\s*[!/?a-zA-Z]", value) and not value.startswith(("MZ", "#!"))
        except UnicodeDecodeError:
            pass
    elif extension == ".docx" and content.startswith(b"PK\x03\x04"):
        try:
            # Requirement: PEOPLE-RESUME-20261201 — 仅检查ZIP目录，不解压或执行内容。
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                names = archive.namelist()
                valid = {"[Content_Types].xml", "word/document.xml", "_rels/.rels"}.issubset(names) and len(names) <= 4096 and not any(name.lower().endswith((".exe", ".dll", ".js", ".vbs", "vbaproject.bin")) or name.startswith("/") or ".." in name.split("/") for name in names)
        except (zipfile.BadZipFile, ValueError):
            pass
    if not valid:
        raise invalid_file()


class PersonAttachmentService:
    def __init__(self, session: AsyncSession, *, actor_id: UUID, trace_id: str):
        self.session, self.actor_id, self.trace_id = session, actor_id, trace_id

    async def require_person(self, person_id: UUID) -> None:
        if await self.session.scalar(select(Person.id).where(Person.id == person_id)) is None:
            raise ApiError(status_code=404, code="PERSON_NOT_FOUND", message="人员不存在")

    def protector(self):
        try:
            return protector_from_settings(get_settings())
        except SensitiveDataError:
            raise ApiError(status_code=503, code="PERSONNEL_SENSITIVE_KEY_UNAVAILABLE", message="附件加密密钥未就绪") from None

    async def audit(self, item: PersonAttachment, action: str, reason: str | None = None) -> None:
        await record_audit_event(self.session, actor_id=self.actor_id, trace_id=self.trace_id,
            action=f"person.attachment.{action}", object_type="person_attachment", object_id=item.id,
            reason=reason, after_payload={"person_id": str(item.person_id), "size_bytes": item.size_bytes, "content_type": item.content_type})

    async def create(self, person_id: UUID, filename: str, content_type: str, content: bytes) -> PersonAttachment:
        await self.require_person(person_id)
        if not 0 < len(content) <= MAX_ATTACHMENT_BYTES:
            raise invalid_file()
        validate_content(content, validate_metadata(filename, content_type))
        item_id = uuid4()
        protected = self.protector().protect(base64.b64encode(content).decode("ascii"), field_code="attachment_content", record_id=item_id, normalizer=lambda value: value, masker=lambda _: "")
        item = PersonAttachment(id=item_id, person_id=person_id, filename=filename, content_type=content_type, size_bytes=len(content), key_version=protected.key_version, nonce=protected.nonce, ciphertext=protected.ciphertext)
        self.session.add(item)
        await self.session.flush()
        await self.audit(item, "upload")
        return item

    async def list(self, person_id: UUID):
        await self.require_person(person_id)
        return (await self.session.scalars(select(PersonAttachment).where(PersonAttachment.person_id == person_id).order_by(PersonAttachment.created_at.desc(), PersonAttachment.id))).all()

    async def download(self, person_id: UUID, attachment_id: UUID, reason: str):
        await self.require_person(person_id)
        item = await self.session.scalar(select(PersonAttachment).options(undefer(PersonAttachment.nonce), undefer(PersonAttachment.ciphertext)).where(PersonAttachment.id == attachment_id, PersonAttachment.person_id == person_id))
        if item is None:
            raise ApiError(status_code=404, code="ATTACHMENT_NOT_FOUND", message="附件不存在")
        try:
            content = base64.b64decode(self.protector().reveal(ProtectedValue(item.key_version, item.nonce, item.ciphertext, "", ""), field_code="attachment_content", record_id=item.id), validate=True)
        except (SensitiveDataError, ValueError):
            raise ApiError(status_code=503, code="ATTACHMENT_UNAVAILABLE", message="附件认证失败，已拒绝读取") from None
        await self.audit(item, "download", reason)
        return item, content
