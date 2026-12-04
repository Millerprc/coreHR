# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
from base64 import b64decode, b64encode
from io import BytesIO

from PIL import Image, PngImagePlugin
from pydantic import ValidationError
import pytest

from hris.core.errors import ApiError
from hris.modules.workflow.ats_home_schemas import ContentWrite, sanitize_image


def test_banner_is_static_pixels_only():
    png = BytesIO()
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("Comment", "synthetic-private-note")
    Image.new("RGB", (16, 16), "red").save(png, format="PNG", pnginfo=metadata)
    result = sanitize_image("data:image/png;base64," + b64encode(png.getvalue()).decode())
    assert result.startswith("data:image/webp;base64,")
    cleaned = b64decode(result.split(",")[1])
    assert b"synthetic-private-note" not in cleaned
    assert Image.open(BytesIO(cleaned)).size == (16, 16)


@pytest.mark.parametrize("value", ["https://example.test/banner.png", "data:image/svg+xml;base64,AA==",
                                   "data:image/png;base64,AA==", "data:image/jpeg;base64,?"])
def test_disallow_external_and_invalid_media(value):
    with pytest.raises(ApiError):
        sanitize_image(value)


@pytest.mark.parametrize("changes", [
    {"link_url": "http://example.test"}, {"link_url": "javascript:void(0)"},
    {"link_url": "https://name:pass@example.test/"}, {"scope": "batch"},
    {"scope": "social", "campus_batch_code": "SYNTH"}, {"starts_on": "2027-02-01", "ends_on": "2027-01-31"},
    {"kind": "notice", "body": ""}, {"kind": "faq", "body": "A", "desktop_image": "not allowed"},
])
def test_content_field_semantics(changes):
    with pytest.raises(ValidationError):
        ContentWrite.model_validate({"kind": "banner", "title": "合成内容", "desktop_image": "placeholder", **changes})
