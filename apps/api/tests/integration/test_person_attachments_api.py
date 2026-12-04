# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

# Requirement: PEOPLE-RESUME-20261201 — synthetic-only attachment security regression.
import base64
import io
import json
import zipfile
from urllib.parse import quote
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import undefer

from hris.core.config import get_settings
from hris.modules.workforce.models import AuditLog
from hris.modules.workforce.person_attachment_models import PersonAttachment
from hris.modules.workforce.person_attachment_service import MAX_ATTACHMENT_BYTES, validate_content

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def synthetic_keys(monkeypatch):
    monkeypatch.setenv("COREHR_PERSONNEL_ENCRYPTION_KEYS", json.dumps({"test-v1": base64.b64encode(bytes(range(32))).decode()}))
    monkeypatch.setenv("COREHR_PERSONNEL_ACTIVE_KEY_VERSION", "test-v1")
    monkeypatch.setenv("COREHR_PERSONNEL_SEARCH_KEY", base64.b64encode(bytes(range(32))).decode())
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def auth(token):
    return {"Authorization": f"Bearer {token}"}


async def person(client, token):
    response = await client.post("/api/v1/workforce/persons", headers=auth(token), json={"legal_name": "Synthetic Attachment Person", "reserve_employee_number": False, "change_reason": "Synthetic attachment test"})
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def test_attachment_roundtrip_and_audit(business_client, admin_token, db_session):
    pid = await person(business_client, admin_token)
    path = f"/api/v1/workforce/persons/{pid}/attachments"
    filename, content = "中文附件.txt", "Synthetic confidential content 中文".encode()
    response = await business_client.post(path, headers={**auth(admin_token), "X-Filename": quote(filename), "Content-Type": "text/plain"}, content=content)
    assert response.status_code == 201, response.text
    item = response.json()
    assert set(item) == {"id", "filename", "content_type", "size_bytes", "created_at"}
    assert item["filename"] == filename
    listing = await business_client.get(path, headers=auth(admin_token))
    assert listing.json() == [item]
    stored = await db_session.scalar(select(PersonAttachment).options(undefer(PersonAttachment.ciphertext), undefer(PersonAttachment.nonce)).where(PersonAttachment.id == UUID(item["id"])))
    assert content not in stored.ciphertext
    assert base64.b64encode(content) not in stored.ciphertext
    download = await business_client.get(f"{path}/{item['id']}/download", params={"reason": "员工档案附件下载"}, headers=auth(admin_token))
    assert download.status_code == 200, download.text
    assert download.content == content
    assert "filename*=UTF-8''" + quote(filename) in download.headers["content-disposition"]
    assert download.headers["cache-control"] == "no-store"
    assert download.headers["x-content-type-options"] == "nosniff"
    other = await person(business_client, admin_token)
    assert (await business_client.get(f"/api/v1/workforce/persons/{other}/attachments/{item['id']}/download", headers=auth(admin_token), params={"reason": "test"})).status_code == 404
    assert (await business_client.get(f"{path}/{item['id']}/download", headers=auth(admin_token))).status_code == 422
    assert (await business_client.get(f"/api/v1/workforce/persons/{uuid4()}/attachments", headers=auth(admin_token))).status_code == 404
    audits = (await db_session.scalars(select(AuditLog).where(AuditLog.object_type == "person_attachment"))).all()
    assert {row.action for row in audits} == {"person.attachment.upload", "person.attachment.download"}
    serialized = repr([(a.before_payload, a.after_payload, a.reason) for a in audits])
    assert filename not in serialized and content.decode() not in serialized
    assert stored.ciphertext.hex() not in serialized


async def test_attachment_access_denied(business_client, admin_token, restricted_token):
    pid = await person(business_client, admin_token)
    path = f"/api/v1/workforce/persons/{pid}/attachments"
    for headers, expected in [({}, 401), (auth(restricted_token), 403)]:
        assert (await business_client.get(path, headers=headers)).status_code == expected
        assert (await business_client.post(path, headers={**headers, "X-Filename": "x.txt", "Content-Type": "text/plain"}, content=b"test")).status_code == expected
        assert (await business_client.get(f"{path}/{uuid4()}/download", params={"reason": "test"}, headers=headers)).status_code == expected


@pytest.mark.parametrize("filename,mime,content", [("x.html", "text/html", b"<html>"), ("x.svg", "image/svg+xml", b"<svg/>"), ("x.txt", "text/plain", b"<script>alert(1)</script>"), ("x.pdf", "application/pdf", b"MZexecutable"), ("x.jpg", "image/png", b"invalid"), ("../x.txt", "text/plain", b"test"), ("x.txt", "text/plain", b"")])
async def test_attachment_invalid_files(business_client, admin_token, filename, mime, content):
    pid = await person(business_client, admin_token)
    path = f"/api/v1/workforce/persons/{pid}/attachments"
    response = await business_client.post(path, headers={**auth(admin_token), "X-Filename": quote(filename), "Content-Type": mime}, content=content)
    assert response.status_code == 422, response.text
    assert (await business_client.get(path, headers=auth(admin_token))).json() == []


async def test_attachment_chunked_limit(business_client, admin_token):
    pid = await person(business_client, admin_token)
    path = f"/api/v1/workforce/persons/{pid}/attachments"
    async def chunks():
        for _ in range(11):
            yield b"x" * (MAX_ATTACHMENT_BYTES // 10)
    response = await business_client.post(path, headers={**auth(admin_token), "X-Filename": "x.txt", "Content-Type": "text/plain"}, content=chunks())
    assert response.status_code == 413
    assert (await business_client.get(path, headers=auth(admin_token))).json() == []


async def test_attachment_supported_signatures():
    validate_content(b"%PDF-1.7\n%%EOF", ".pdf")
    validate_content(b"\xff\xd8\xff\x00\xff\xd9", ".jpg")
    validate_content(b"\x89PNG\r\n\x1a\nIEND\xaeB`\x82", ".png")
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        for name in ["[Content_Types].xml", "word/document.xml", "_rels/.rels"]:
            archive.writestr(name, "synthetic")
    validate_content(data.getvalue(), ".docx")
