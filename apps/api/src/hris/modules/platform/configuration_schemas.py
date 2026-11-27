# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ConfigurationRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class DictionaryCreate(ConfigurationRequest):
    code: str = Field(pattern=r"^[A-Z][A-Z0-9_]{1,99}$")
    name: str = Field(min_length=1, max_length=200)
    english_name: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=1000)


class DictionaryUpdate(ConfigurationRequest):
    code: str | None = Field(default=None, pattern=r"^[A-Z][A-Z0-9_]{1,99}$")
    name: str | None = Field(default=None, min_length=1, max_length=200)
    english_name: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def validate_changes(self) -> "DictionaryUpdate":
        if not self.model_fields_set or any(getattr(self, key) is None for key in {"code", "name"} & self.model_fields_set):
            raise ValueError("须提供修改内容，编号和名称不能为空")
        return self


class DictionaryItemCreate(ConfigurationRequest):
    code: str = Field(pattern=r"^[A-Z0-9][A-Z0-9_-]{0,99}$")
    name: str = Field(min_length=1, max_length=200)
    english_name: str | None = Field(default=None, max_length=200)
    parent_item_id: UUID | None = None
    sort_order: int = Field(default=0, ge=0)
    description: str | None = Field(default=None, max_length=1000)


class DictionaryItemUpdate(ConfigurationRequest):
    code: str | None = Field(default=None, pattern=r"^[A-Z0-9][A-Z0-9_-]{0,99}$")
    name: str | None = Field(default=None, min_length=1, max_length=200)
    english_name: str | None = Field(default=None, max_length=200)
    parent_item_id: UUID | None = None
    sort_order: int | None = Field(default=None, ge=0)
    description: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_change(self) -> "DictionaryItemUpdate":
        if not self.model_fields_set:
            raise ValueError("至少提供一个修改字段")
        if any(getattr(self, key) is None for key in {"code", "name", "sort_order"} & self.model_fields_set):
            raise ValueError("编号、名称和排序不能为空")
        return self


class DictionaryItemDeactivate(ConfigurationRequest):
    reason: str = Field(min_length=1, max_length=500)


class DictionaryItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    dictionary_id: UUID
    parent_item_id: UUID | None
    code: str
    name: str
    english_name: str | None
    sort_order: int
    level: int
    description: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class DictionaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    name: str
    english_name: str | None
    description: str | None
    source: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class DictionaryListResponse(BaseModel):
    items: list[DictionaryResponse]
    total: int
    limit: int
    offset: int


class DictionaryItemListResponse(BaseModel):
    items: list[DictionaryItemResponse]
    total: int
