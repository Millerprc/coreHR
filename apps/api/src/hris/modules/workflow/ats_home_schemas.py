# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
from base64 import b64decode, b64encode
from binascii import Error
from datetime import date
from io import BytesIO
from typing import Literal
from uuid import UUID

from PIL import Image
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, TypeAdapter, model_validator

from hris.core.errors import ApiError

Kind = Literal["banner", "notice", "faq"]
Scope = Literal["all", "social", "campus", "batch"]
IMAGE_LIMIT = 256 * 1024
FORMATS = {"image/png": "PNG", "image/jpeg": "JPEG", "image/webp": "WEBP"}


def sanitize_image(value: str) -> str:
    """Banner 不访问外站或发布原始附件；仅保留单帧的像素内容，不传 GPS/EXIF。"""
    header, _, encoded = value.partition(",")
    mime = next((key for key in FORMATS if header == f"data:{key};base64"), None)
    try:
        if mime is None:
            raise ValueError
        raw = b64decode(encoded, validate=True)
        if not 0 < len(raw) <= IMAGE_LIMIT:
            raise ValueError
        with Image.open(BytesIO(raw), formats=[FORMATS[mime]]) as image:
            w, h = image.size
            if max(w, h) > 4096 or w * h > 8_000_000 or getattr(image, "n_frames", 1) != 1:
                raise ValueError
            # JPEG/PNG/WebP 输入被统一重新编码；不透传元数据与尾随内容。
            pixels = image.convert("RGBA" if image.has_transparency_data else "RGB")
            output = BytesIO()
            pixels.save(output, format="WEBP", quality=85, method=2, exif=b"", icc_profile=b"", xmp=b"")
            if output.tell() > IMAGE_LIMIT:
                raise ValueError
        return "data:image/webp;base64," + b64encode(output.getvalue()).decode("ascii")
    except (ValueError, Error, OSError, SyntaxError, Image.DecompressionBombError):
        raise ApiError(status_code=422, code="ATS_HOME_IMAGE_INVALID",
                       message="请上传静态 PNG、JPEG 或 WebP 图片，单边不超过 4096 像素，"
                               "总像素不超过 800 万，原图和发布图均不超过 256 KiB") from None


class ContentWrite(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kind: Kind
    scope: Scope = "all"
    campus_batch_code: str | None = Field(None, min_length=1, max_length=50)
    title: str = Field(min_length=1, max_length=120)
    body: str = Field("", max_length=4000)
    desktop_image: str | None = Field(None, max_length=350_000)
    mobile_image: str | None = Field(None, max_length=350_000)
    link_url: str | None = Field(None, max_length=2048)
    sort_order: int = Field(0, ge=0, le=99_999)
    pinned: bool = False
    starts_on: date | None = None
    ends_on: date | None = None

    @model_validator(mode="after")
    def check_content(self):
        if any("\x00" in value for value in (self.title, self.body, self.campus_batch_code or "", self.link_url or "")):
            raise ValueError("运营文案不能包含空字符")
        if (self.scope == "batch") != bool(self.campus_batch_code):
            raise ValueError("仅批次投放须选择一个校招批次")
        if self.starts_on and self.ends_on and self.starts_on > self.ends_on:
            raise ValueError("投放截止日期不能早于开始日期")
        if self.kind == "banner" and not self.desktop_image:
            raise ValueError("Banner 需要上传桌面图片")
        if self.kind != "banner" and (not self.body or self.desktop_image or self.mobile_image or self.link_url):
            raise ValueError("公告与常见问题需要填写纯文本正文，不支持附图或跳转链接")
        if self.link_url:
            parsed = TypeAdapter(HttpUrl).validate_python(self.link_url)
            if (parsed.scheme != "https" or parsed.username or parsed.password or
                    not self.link_url.lower().startswith("https://") or "\\" in self.link_url or
                    any(ord(c) <= 32 or ord(c) == 127 for c in self.link_url)):
                raise ValueError("仅支持不含账号密码的 HTTPS 跳转链接")
        return self


class Summary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    kind: Kind
    scope: Scope
    campus_batch_code: str | None
    title: str
    status: Literal["draft", "published"]
    revision: int
    sort_order: int
    pinned: bool
    starts_on: date | None
    ends_on: date | None


class PublicContent(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    kind: Kind
    title: str
    body: str
    desktop_image: str | None
    mobile_image: str | None
    link_url: str | None


class Detail(Summary, PublicContent):
    pass


class Page(BaseModel):
    total: int
    items: list[Summary]


class Feed(BaseModel):
    items: list[PublicContent]
