# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""PEOPLE-AVATAR-20261201: validate, strip metadata and encrypt locally."""
import base64
import io
import warnings
from uuid import UUID, uuid4
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool
from hris.core.config import get_settings
from hris.core.errors import ApiError
from hris.core.personnel_security import ProtectedValue, SensitiveDataError, protector_from_settings
from hris.modules.platform.audit_service import record_audit_event
from hris.modules.workforce.models import Person
from hris.modules.workforce.person_avatar_models import PersonAvatar

MAX_BYTES = 2 * 1024 * 1024
MAX_PIXELS = 16_000_000
MIME_FORMAT = {"image/png": "PNG", "image/jpeg": "JPEG"}


def invalid_image():
    return ApiError(status_code=422, code="AVATAR_INVALID", message="头像须为有效的静态JPEG/PNG图片，像素不超过1600万")


def prepare_avatar(content: bytes, content_type: str) -> bytes:
    if not 0 < len(content) <= MAX_BYTES or content_type not in MIME_FORMAT:
        raise invalid_image()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(content)) as source:
                if source.format != MIME_FORMAT[content_type] or source.width * source.height > MAX_PIXELS or getattr(source, "n_frames", 1) != 1:
                    raise invalid_image()
                source.verify()
            with Image.open(io.BytesIO(content)) as source:
                source.load()
                oriented = ImageOps.exif_transpose(source)
                oriented.thumbnail((256, 256), Image.Resampling.LANCZOS)
                # New pixel-only image prevents EXIF/ICC/text metadata propagation.
                rgba = oriented.convert("RGBA")
                clean = Image.frombytes("RGBA", rgba.size, rgba.tobytes())
                output = io.BytesIO()
                clean.save(output, format="PNG")
                return output.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise invalid_image() from None


class PersonAvatarService:
    def __init__(self, session: AsyncSession, *, actor_id: UUID, trace_id: str):
        self.session, self.actor_id, self.trace_id = session, actor_id, trace_id

    async def require_person(self, person_id: UUID, *, lock: bool = False):
        query = select(Person.id).where(Person.id == person_id)
        if lock:
            query = query.with_for_update()
        if await self.session.scalar(query) is None:
            raise ApiError(status_code=404, code="PERSON_NOT_FOUND", message="人员不存在")

    def protector(self):
        try:
            return protector_from_settings(get_settings())
        except SensitiveDataError:
            raise ApiError(status_code=503, code="AVATAR_KEY_UNAVAILABLE", message="头像加密密钥未就绪") from None

    async def save(self, person_id: UUID, content: bytes, content_type: str) -> UUID:
        png = await run_in_threadpool(prepare_avatar, content, content_type)
        # Lock even when no avatar exists yet: concurrent inserts/replacements serialize.
        await self.require_person(person_id, lock=True)
        version = uuid4()
        protected = self.protector().protect(base64.b64encode(png).decode("ascii"),
            field_code="person_avatar", record_id=person_id, normalizer=lambda value: value, masker=lambda _: "")
        item = await self.session.get(PersonAvatar, person_id)
        if item is None:
            item = PersonAvatar(person_id=person_id)
            self.session.add(item)
        item.version, item.key_version = version, protected.key_version
        item.nonce, item.ciphertext = protected.nonce, protected.ciphertext
        await self.session.flush()
        await record_audit_event(self.session, actor_id=self.actor_id, trace_id=self.trace_id,
            action="person.avatar.replace", object_type="person_avatar", object_id=person_id,
            after_payload={"version": str(version)})
        return version

    async def read(self, person_id: UUID) -> bytes | None:
        await self.require_person(person_id)
        item = await self.session.get(PersonAvatar, person_id)
        if item is None:
            return None
        try:
            return base64.b64decode(self.protector().reveal(
                ProtectedValue(item.key_version, item.nonce, item.ciphertext, "", ""),
                field_code="person_avatar", record_id=person_id), validate=True)
        except (SensitiveDataError, ValueError):
            raise ApiError(status_code=503, code="AVATAR_UNAVAILABLE", message="头像认证失败，已拒绝读取") from None
