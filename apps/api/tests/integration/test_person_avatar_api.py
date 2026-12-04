# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""PEOPLE-AVATAR-20261201: synthetic image safety, permissions and local ciphertext."""
import io
import json
from uuid import uuid4
from PIL import Image, PngImagePlugin
from sqlalchemy import select, func
from hris.core.config import get_settings
from hris.modules.workforce.models import Person, AuditLog
from hris.modules.workforce.person_avatar_models import PersonAvatar
from hris.modules.workforce.person_avatar_service import MAX_BYTES
from hris.modules.platform.models import Permission, Role, RolePermission
from .conftest import _seed_access_token
from .test_personnel_record_api import _configure_synthetic_keys


def picture(fmt="PNG", size=(320, 200), color="red", animated=False):
    output = io.BytesIO()
    image = Image.new("RGB", size, color)
    options = {}
    if animated:
        options.update(save_all=True, append_images=[Image.new("RGB", size, "blue")], duration=100, loop=0)
    if fmt == "PNG":
        metadata = PngImagePlugin.PngInfo(); metadata.add_text("Private", "synthetic secret metadata")
        options["pnginfo"] = metadata
    image.save(output, format=fmt, **options)
    return output.getvalue()


async def test_avatar_storage_permissions_replacement_and_aad(business_client, db_session, admin_token, restricted_token, monkeypatch):
    _configure_synthetic_keys(monkeypatch)
    try:
        person, other = [Person(legal_name=name, display_name=name) for name in ("Synthetic A", "Synthetic B")]
        db_session.add_all([person, other]); await db_session.flush()
        path = f"/api/v1/workforce/persons/{person.id}/avatar"
        headers = {"Authorization": f"Bearer {admin_token}", "Content-Type": "image/png"}
        viewer = await _seed_access_token(db_session, username="avatarviewer", role_code="AVATAR_VIEWER",
            permission_code="PERSON_VIEW", raw_token="synthetic-avatar-viewer")
        view_headers = {"Authorization": f"Bearer {viewer}"}
        assert (await business_client.get(path)).status_code == 401
        assert (await business_client.get(path, headers={"Authorization": f"Bearer {restricted_token}"})).status_code == 403
        assert (await business_client.get(path, headers=view_headers)).status_code == 204
        assert (await business_client.get(f"/api/v1/workforce/persons/{uuid4()}/avatar", headers=view_headers)).status_code == 404
        assert (await business_client.put(path, headers={**view_headers, "Content-Type": "image/png"}, content=picture())).status_code == 403
        # Add only PERSON_EDIT_BASIC, never a sensitive permission, to prove separation.
        role = await db_session.scalar(select(Role).where(Role.code == "AVATAR_VIEWER"))
        permission = await db_session.scalar(select(Permission).where(Permission.code == "PERSON_EDIT_BASIC"))
        db_session.add(RolePermission(role_id=role.id, permission_id=permission.id)); await db_session.flush()
        uploaded = await business_client.put(path, headers={**view_headers, "Content-Type": "image/png"}, content=picture())
        assert uploaded.status_code == 200, uploaded.text
        assert (await business_client.get(f"/api/v1/workforce/persons/{person.id}/attachments", headers=view_headers)).status_code == 403
        read = await business_client.get(path, headers=view_headers)
        assert read.status_code == 200 and read.headers["content-type"] == "image/png"
        assert read.headers["cache-control"] == "no-store" and read.headers["x-content-type-options"] == "nosniff"
        with Image.open(io.BytesIO(read.content)) as result:
            assert max(result.size) == 256 and "Private" not in result.info and not result.getexif()
        record = await db_session.get(PersonAvatar, person.id)
        assert record.ciphertext != read.content and not record.ciphertext.startswith(b"\x89PNG")
        replaced = await business_client.put(path, headers={**headers, "Content-Type": "image/jpeg"}, content=picture("JPEG", color="blue"))
        assert replaced.status_code == 200 and replaced.json()["version"] != uploaded.json()["version"]
        assert await db_session.scalar(select(func.count()).select_from(PersonAvatar)) == 1
        assert (await business_client.get(path, headers=view_headers)).content != read.content
        logs = (await db_session.scalars(select(AuditLog).where(AuditLog.action == "person.avatar.replace"))).all()
        assert len(logs) == 2 and all(set(log.after_payload) == {"version"} for log in logs)
        assert "synthetic secret metadata" not in json.dumps([log.after_payload for log in logs])
        # Copying ciphertext to another person's row must fail authentication.
        db_session.add(PersonAvatar(person_id=other.id, version=uuid4(), key_version=record.key_version,
            nonce=record.nonce, ciphertext=record.ciphertext)); await db_session.flush()
        assert (await business_client.get(f"/api/v1/workforce/persons/{other.id}/avatar", headers=view_headers)).status_code == 503
    finally:
        get_settings.cache_clear()


async def test_avatar_rejects_bad_formats_sizes_and_animation(business_client, db_session, admin_token, monkeypatch):
    _configure_synthetic_keys(monkeypatch)
    try:
        person = Person(legal_name="Synthetic", display_name="Synthetic")
        db_session.add(person); await db_session.flush()
        path = f"/api/v1/workforce/persons/{person.id}/avatar"
        headers = {"Authorization": f"Bearer {admin_token}", "Content-Type": "image/png"}
        for content, mime in [(b"", "image/png"), (b"fake", "image/png"), (b"<svg/>", "image/svg+xml"),
            (picture("JPEG"), "image/png"), (picture(animated=True), "image/png"),
            (picture(size=(4001, 4000)), "image/png"), (picture()[:64], "image/png")]:
            response = await business_client.put(path, headers={**headers, "Content-Type": mime}, content=content)
            assert response.status_code == 422, response.text
        assert (await business_client.put(path, headers=headers, content=b"x"*MAX_BYTES)).status_code == 422
        async def oversized():
            yield b"x" * MAX_BYTES
            yield b"x"
        assert (await business_client.put(path, headers=headers, content=oversized())).status_code == 413
        png = picture()
        padded_valid = png + b"\x00" * (MAX_BYTES-len(png))
        assert (await business_client.put(path, headers=headers, content=padded_valid)).status_code == 200
    finally:
        get_settings.cache_clear()
