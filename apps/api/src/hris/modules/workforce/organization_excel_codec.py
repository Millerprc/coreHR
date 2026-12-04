# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""ORG-IMPORT-20261118: bounded XLSX upload, dry-run and atomic organization creation."""
from datetime import date, datetime
from io import BytesIO
from zipfile import BadZipFile, ZipFile


from hris.core.errors import ApiError
from hris.shared.excel_templates import add_dropdowns

HEADERS = ("组织编号", "部门名称", "部门类型代码", "上级部门编号", "生效日期", "国家代码", "变更原因")
# IMPORT-HEADERS-20261130: bilingual display only; keep internal keys and old templates compatible.
HEADER_KEYS = ("code", "name", "organization_type_code", "parent_code", "effective_from", "country_code", "change_reason")
BILINGUAL_HEADERS = tuple(f"{label}({key})" for label, key in zip(HEADERS, HEADER_KEYS))
MAX_FILE = 4 * 1024 * 1024


def invalid(message: str) -> ApiError:
    return ApiError(status_code=422, code="ORGANIZATION_EXCEL_INVALID", message=message)


def template_bytes(types: dict[str, str] | None = None, parents: dict[str, str] | None = None) -> bytes:
    Workbook, _ = excel_library()
    book = Workbook()
    sheet = book.active
    sheet.title = "部门导入"
    sheet.append(BILINGUAL_HEADERS)
    sheet.freeze_panes = "A2"
    for row in range(2, 502):
        sheet.cell(row, 1).number_format = "@"
        sheet.cell(row, 4).number_format = "@"
    for col, header in zip("ABCDEFG", BILINGUAL_HEADERS):
        sheet.column_dimensions[col].width = max(24, len(header) + 10)
    notes = book.create_sheet("填写说明")
    for line in ["仅新增部门，不覆盖已有编号；最多500行。",
                 "按表头填写，编号请用文本格式，保留前导零。生效日期：YYYY-MM-DD或Excel日期。",
                 "部门类型代码须已在基础资料中启用；上级部门必须填写已有编号或本文件内的组织编号。",
                 "只有空组织库允许一条无上级的根组织；文件内可先写子部门，系统按父级依赖处理。",
                 "国家代码可空，其余除首根的上级编号外均必填。禁止公式、宏和外部链接。",
                 "不导入法人公司、负责人、成本中心等关联信息；创建后到详情维护。",
                 "预校验不写数据，确认导入会重新校验；任一错误整批不写入。"]:
        notes.append([line])
    # EXCEL-OPTIONS-20261201: allow newly imported parent codes outside the snapshot dropdown.
    add_dropdowns(book, sheet, {3: list(types or {}), 4: list(parents or {})},
                  allow_other_columns={4}, reference_labels={3: types or {}, 4: parents or {}})
    notes.append(["下拉为下载时快照；编号对应名称见选项参考。上级部门也可手填本文件中新部门的编号。"])
    output = BytesIO()
    book.save(output)
    book.close()
    return output.getvalue()


def read_rows(content: bytes) -> list[tuple[int, dict[str, str]]]:
    _, load_workbook = excel_library()
    if len(content) > MAX_FILE:
        raise invalid("文件不能超过4MiB")
    try:
        with ZipFile(BytesIO(content)) as archive:
            entries = archive.infolist()
            if len(entries) > 128 or sum(e.file_size for e in entries) > 16 * 1024 * 1024:
                raise invalid("Excel展开内容过大")
            for entry in entries:
                if entry.flag_bits & 1 or entry.file_size > max(entry.compress_size, 1) * 200:
                    raise invalid("不接受加密或异常压缩文件")
                if "vbaproject" in entry.filename.lower() or "externallinks/" in entry.filename.lower():
                    raise invalid("不接受宏或外部链接")
        book = load_workbook(BytesIO(content), read_only=True, data_only=False, keep_links=False)
        try:
            if "部门导入" not in book.sheetnames:
                raise invalid("请使用下载的模板，保留部门导入工作表")
            sheet = book["部门导入"]
            if (sheet.max_row or 0) > 501 or (sheet.max_column or 0) > 7:
                raise invalid("最多500行、7列，请删除多余格式行列")
            # Do not trust producer-supplied worksheet dimensions: scan actual rows,
            # stopping before a forged sparse row index can allocate unbounded gaps.
            sheet.reset_dimensions()
            rows = []
            for number, cells in enumerate(sheet.iter_rows(), 1):
                if number > 501 or len(cells) > 7:
                    raise invalid("最多500行、7列")
                rows.append(cells)
            headers = tuple(str(c.value or "").strip() for c in rows[0]) if rows else ()
            if len(headers) != len(HEADERS) or any(
                value not in (label, key, bilingual)
                for value, label, key, bilingual in zip(headers, HEADERS, HEADER_KEYS, BILINGUAL_HEADERS)
            ):
                raise invalid("表头与模板不一致")
            result = []
            for number, cells in enumerate(rows[1:], 2):
                if all(c.value is None for c in cells):
                    continue
                if any(c.data_type == "f" for c in cells):
                    raise invalid(f"第{number}行含公式，请粘贴为值")
                values = []
                for cell in cells:
                    value = cell.value
                    if isinstance(value, datetime):
                        value = value.date().isoformat()
                    elif isinstance(value, date):
                        value = value.isoformat()
                    elif isinstance(value, int):
                        value = str(value)
                    elif value is not None and not isinstance(value, str):
                        raise invalid(f"第{number}行含不支持的单元格类型")
                    values.append(str(value or "").strip())
                values.extend([""] * (7 - len(values)))
                result.append((number, dict(zip(HEADERS, values))))
            if not result:
                raise invalid("模板内没有数据行")
            return result
        finally:
            book.close()
    except ApiError:
        raise
    except Exception as exc:
        # Parser exceptions are invalid files; never return XML or internal paths.
        raise invalid("无法读取Excel，请使用有效的.xlsx模板文件") from exc


def excel_library():
    # Lazy import keeps existing API routes available during staged dependency upgrades.
    try:
        import defusedxml  # noqa: F401 -- required to harden openpyxl's XML parser
        from openpyxl import Workbook, load_workbook
        return Workbook, load_workbook
    except ImportError as exc:
        raise ApiError(status_code=503, code="EXCEL_DEPENDENCY_UNAVAILABLE",
                       message="Excel组件未安装，请升级API运行镜像") from exc
