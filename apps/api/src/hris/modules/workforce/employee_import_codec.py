# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""EMP-IMPORT-20261130: bilingual CSV in memory; never persist source personal data."""
import csv
import re
from datetime import date, datetime
from io import BytesIO, StringIO
from zipfile import ZipFile

from hris.core.errors import ApiError

MAX_FILE = 4 * 1024 * 1024
MAX_ROWS = 500
HEADERS = (
    ("员工编码", "employee_number"), ("员工姓名", "legal_name"),
    ("所属组织", "organization"), ("所属职位", "job"),
    ("劳动关系法人公司", "legal_entity"), ("员工类型", "employee_type"),
    ("任职状态", "employment_status"), ("主要任职", "is_primary"),
    ("变动操作", "operation"), ("变动类型", "change_type"),
    ("变动原因", "change_reason"), ("身份证号码", "national_id"),
    ("护照号码", "passport_number"), ("护照签发国家", "passport_country"),
    ("性别", "gender_code"), ("出生日期", "birth_date"),
    ("入职日期", "hire_date"), ("参加工作时间", "first_work_date"),
    ("职级", "level"), ("职等", "grade"), ("描述", "notes"),
    ("生效日期", "effective_from"), ("离职日期", "end_date"),
    ("手机号码", "phone"), ("Nickname", "nickname"),
)
REQUIRED = {"employee_number", "legal_name", "organization", "job", "legal_entity",
            "employee_type", "employment_status", "hire_date", "effective_from"}
LABELS = dict((key, label) for label, key in HEADERS)
ALIASES = {value: key for label, key in HEADERS for value in (label, key)} | {
    "工号": "employee_number", "姓名": "legal_name", "部门": "organization",
    "职位": "job", "法人公司": "legal_entity", "劳动关系法人": "legal_entity",
    "用工关系状态": "employee_type", "员工状态": "employment_status",
    "昵称": "nickname", "nickname": "nickname", "显示名": "display_name",
    "display_name": "display_name",
}
DATES = {"birth_date", "hire_date", "first_work_date", "effective_from", "end_date"}
ENUMS = {
    "employment_status": {"待入职": "pending_start", "在职": "active", "离职": "terminated",
                          "pending_start": "pending_start", "active": "active", "terminated": "terminated", "ended": "terminated"},
    "is_primary": {"是": "true", "否": "false", "true": "true", "false": "false", "1": "true", "0": "false"},
    "operation": {"员工初始化": "initialize", "初始化": "initialize", "initialize": "initialize"},
    "change_type": {"员工初始化": "initialize", "初始化": "initialize", "initialize": "initialize"},
    "gender_code": {"男": "M", "女": "F", "未知": "U", "未说明": "U", "m": "M", "f": "F", "u": "U"},
}


def invalid(message: str) -> ApiError:
    return ApiError(status_code=422, code="EMPLOYEE_CSV_INVALID", message=message)


def template_bytes() -> bytes:
    """Header-only template: no synthetic identity mistaken for an actual employee."""
    output = StringIO(newline="")
    csv.writer(output).writerow([f"{label}({key})" for label, key in HEADERS])
    return output.getvalue().encode("utf-8-sig")


def excel_template_bytes(options: dict[int, list[str]], labels: dict[int, dict[str, str]]) -> bytes:
    # EXCEL-OPTIONS-20261201: refresh options at download; never include employee sample records.
    from hris.modules.workforce.organization_excel_codec import excel_library
    from hris.shared.excel_templates import add_dropdowns
    Workbook, _ = excel_library()
    book = Workbook()
    sheet = book.active
    sheet.title = "员工导入"
    sheet.append([f"{label}({key})" for label, key in HEADERS])
    sheet.freeze_panes = "A2"
    from openpyxl.utils import get_column_letter
    for column in range(1, len(HEADERS) + 1):
        sheet.column_dimensions[get_column_letter(column)].width = 28
        for row in range(2, 502):
            sheet.cell(row, column).number_format = "@"
    add_dropdowns(book, sheet, options, allow_other_columns=set(options), reference_labels=labels)
    notes = book.create_sheet("填写说明")
    for line in ["仅初始化新增员工；最多500行、4MiB。工号、证件和电话按文本填写。",
                 "下拉为下载时已启用资料快照；代码对应名称见选项参考。资料变化请重新下载。",
                 "支持手填编号或唯一名称；历史/未来任职按填写的日期重新校验。",
                 "职级、职等分别选择，必须同时填写且符合职位区间；下拉不自动级联。",
                 "日期填写YYYY-MM-DD；必填字段和业务校验与CSV一致，确认时整批重新校验。"]:
        notes.append([line])
    output = BytesIO()
    book.save(output)
    book.close()
    return output.getvalue()


def _excel_as_csv(content: bytes) -> bytes:
    from hris.modules.workforce.organization_excel_codec import excel_library
    _, load = excel_library()
    try:
        with ZipFile(BytesIO(content)) as archive:
            entries = archive.infolist()
            if len(entries) > 128 or sum(e.file_size for e in entries) > 16 * 1024 * 1024:
                raise invalid("Excel展开内容过大")
            for entry in entries:
                if entry.flag_bits & 1 or entry.file_size > max(entry.compress_size, 1) * 200:
                    raise invalid("不支持加密或异常压缩文件")
                if "vbaproject" in entry.filename.lower() or "externallinks/" in entry.filename.lower():
                    raise invalid("不支持宏或外部链接")
        book = load(BytesIO(content), read_only=True, data_only=False, keep_links=False)
        try:
            if "员工导入" not in book.sheetnames:
                raise invalid("请保留模板中的员工导入工作表")
            sheet = book["员工导入"]
            if (sheet.max_row or 0) > 501 or (sheet.max_column or 0) > len(HEADERS) + 1:
                raise invalid("最多500行，请删除多余行列")
            sheet.reset_dimensions()
            output = StringIO(newline="")
            writer = csv.writer(output)
            width = 0
            for number, cells in enumerate(sheet.iter_rows(), 1):
                if number > 501 or len(cells) > len(HEADERS) + 1:
                    raise invalid("最多500行，请删除多余行列")
                values = []
                for cell in cells:
                    if cell.data_type == "f":
                        raise invalid(f"第{number}行含公式，请粘贴为值")
                    value = cell.value
                    if isinstance(value, datetime):
                        value = value.date().isoformat()
                    elif isinstance(value, date):
                        value = value.isoformat()
                    values.append("" if value is None else str(value))
                if number == 1:
                    width = len(values)
                writer.writerow(values + [""] * max(0, width - len(values)))
            return output.getvalue().encode("utf-8-sig")
        finally:
            book.close()
    except ApiError:
        raise
    except Exception as exc:
        raise invalid("无法读取Excel，请使用有效的.xlsx模板") from exc


def header_key(value: str) -> str:
    value = value.strip()
    if value in ALIASES:
        return ALIASES[value]
    pair = re.fullmatch(r"(.+?)\s*[（(]\s*([A-Za-z_]+)\s*[）)]", value)
    if pair:
        label, key = pair.group(1).strip(), pair.group(2)
        if key in ALIASES and ALIASES.get(label) == ALIASES[key]:
            return ALIASES[key]
    raise invalid("存在无法识别的表头；请使用中文、英文字段名或下载的双语模板")


def normalize_value(key: str, value: str) -> str:
    value = value.strip()
    if key in ENUMS:
        return ENUMS[key].get(value, ENUMS[key].get(value.lower(), value))
    if key == "passport_country":
        return value.upper()
    if key in {"level", "grade"} and value == "-":
        return ""
    if key in DATES and re.fullmatch(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}", value):
        try:
            return date(*(int(part) for part in re.split(r"[-/]", value))).isoformat()
        except ValueError:
            pass  # Row validation gives a field-specific error, never replaces an invalid date.
    return value


def read_rows(content: bytes) -> list[tuple[int, dict[str, str]]]:
    if not content or len(content) > MAX_FILE:
        raise invalid("请选择非空且不超过4MiB的Excel或CSV文件")
    # EXCEL-OPTIONS-20261201: recognize XLSX without sending private local filenames.
    if content.startswith(b"PK"):
        content = _excel_as_csv(content)
    try:
        decoded = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            decoded = content.decode("gb18030")
        except UnicodeDecodeError as exc:
            raise invalid("文件编码无法识别，请另存为UTF-8 CSV") from exc
    if "\x00" in decoded:
        raise invalid("文件不是有效CSV；请勿上传Excel工作簿或二进制文件")
    reader = csv.reader(StringIO(decoded, newline=""), strict=True)
    try:
        raw_headers = next(reader, [])
        keys = [header_key(header) for header in raw_headers]
        if len(keys) != len(set(keys)):
            raise invalid("表头重复：同一字段不能同时使用中文和英文列")
        missing = REQUIRED.difference(keys)
        if missing:
            raise invalid("缺少必填列：" + "、".join(LABELS[key] for key in LABELS if key in missing))
        rows = []
        while True:
            number = reader.line_num + 1
            cells = next(reader, None)
            if cells is None:
                break
            if not cells or all(not cell.strip() for cell in cells):
                continue
            if len(cells) != len(keys):
                raise invalid(f"第{number}行列数与表头不一致；内容有逗号时请使用Excel/WPS保存CSV")
            if any(len(cell) > 10_000 for cell in cells):
                raise invalid(f"第{number}行存在过长的单元格")
            rows.append((number, {key: normalize_value(key, cell) for key, cell in zip(keys, cells)}))
            if len(rows) > MAX_ROWS:
                raise invalid("每次最多导入500行员工，请拆分文件")
    except csv.Error as exc:
        raise invalid("CSV格式无效，请检查引号或另存为CSV后重试") from exc
    if not rows:
        raise invalid("模板内没有员工数据，请从第2行开始填写")
    return rows
