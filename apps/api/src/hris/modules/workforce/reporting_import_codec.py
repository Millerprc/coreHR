# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""REPORTING-IMPORT-20261201: bounded bilingual files, kept in memory only."""
import csv
import re
from datetime import date, datetime
from io import BytesIO, StringIO
from zipfile import ZipFile

from hris.core.errors import ApiError
from hris.modules.workforce.organization_excel_codec import excel_library
from hris.shared.excel_templates import add_dropdowns

MAX_FILE = 4 * 1024 * 1024
HEADERS = {'manager_employee_number': '上级工号', 'subordinate_employee_number': '下级工号',
           'relation_type': '关系类型', 'effective_from': '生效日期', 'effective_to': '失效日期'}


def invalid(message: str) -> ApiError:
    return ApiError(status_code=422, code='REPORTING_IMPORT_INVALID', message=message)


def template_bytes(people: dict[str, str] | None = None) -> bytes:
    Workbook, _ = excel_library()
    book = Workbook()
    sheet = book.active
    sheet.title = '汇报关系导入'
    sheet.append([f'{label}({key})' for key, label in HEADERS.items()])
    sheet.freeze_panes = 'A2'
    for col in 'ABCDE':
        sheet.column_dimensions[col].width = 40
    for row in range(2, 502):
        for col in (1, 2):
            sheet.cell(row, col).number_format = '@'
    notes = book.create_sheet('填写说明')
    for text in ['仅新增，最多500行/4MiB；工号为6位文本，保留前导零。',
                 '关系类型：直属/实线/direct 或 虚线/dotted。',
                 '日期：YYYY-MM-DD，失效日期可空；其余字段必填。失效当天不再有效。',
                 '不覆盖已有关系；预览不写入，确认会重新校验，任一错误整批不写入。',
                 '支持中文、英文、双语表头；禁止公式、宏、外部链接。']:
        notes.append([text])
    # EXCEL-OPTIONS-20261201: only explicitly authorized personnel options arrive here.
    add_dropdowns(book, sheet, {1: list(people or {}), 2: list(people or {}), 3: ['直属', '虚线']},
                  reference_labels={1: people or {}, 2: people or {}})
    notes.append(['工号选项及姓名见选项参考；没有人员读取权限时不附人员清单。新增资料后请重新下载。'])
    output = BytesIO()
    book.save(output)
    book.close()
    return output.getvalue()


def _key(value: str) -> str:
    for key, label in HEADERS.items():
        if value in (key, label) or re.fullmatch(re.escape(label) + r'\s*[（(]\s*' + key + r'\s*[）)]', value):
            return key
    raise invalid(f'无法识别表头：{value[:80]}；请使用下载的模板')


def read_rows(content: bytes, filename: str) -> list[tuple[int, dict[str, str]]]:
    if not content or len(content) > MAX_FILE:
        raise invalid('请选择非空且不超过4MiB的文件')
    if filename.lower().endswith('.csv'):
        try:
            decoded = content.decode('utf-8-sig')
        except UnicodeDecodeError:
            try:
                decoded = content.decode('gb18030')
            except UnicodeDecodeError as exc:
                raise invalid('请另存为UTF-8 CSV文件') from exc
        if '\x00' in decoded:
            raise invalid('不是有效CSV文件')
        try:
            reader = csv.reader(StringIO(decoded, newline=''), strict=True)
            numbered = []
            for cells in reader:
                numbered.append((reader.line_num, cells))
                if len(numbered) > 501:
                    raise invalid('每次最多500行')
        except csv.Error as exc:
            raise invalid('CSV格式错误，请检查引号或另存为CSV') from exc
    elif filename.lower().endswith('.xlsx'):
        numbered = _excel_rows(content)
    else:
        raise invalid('仅支持.xlsx或.csv文件')
    if not numbered:
        raise invalid('文件缺少表头')
    keys = [_key(str(value).strip()) for value in numbered[0][1]]
    if len(set(keys)) != len(keys):
        raise invalid('表头重复，同一字段只能出现一次')
    missing = set(HEADERS) - {'effective_to'} - set(keys)
    if missing:
        raise invalid('缺少必填列：' + '、'.join(HEADERS[key] for key in HEADERS if key in missing))
    result = []
    for number, cells in numbered[1:]:
        if all(not str(value).strip() for value in cells):
            continue
        if filename.lower().endswith('.xlsx') and len(cells) < len(keys):
            cells = [*cells, *([''] * (len(keys) - len(cells)))]
        if len(cells) != len(keys):
            raise invalid(f'第{number}行列数与表头不一致')
        if any(len(str(value)) > 200 for value in cells):
            raise invalid(f'第{number}行单元格内容过长')
        result.append((number, {key: str(value).strip() for key, value in zip(keys, cells)}))
    if not result:
        raise invalid('模板内没有数据，请从第2行开始填写')
    return result


def _excel_rows(content: bytes) -> list[tuple[int, list[str]]]:
    _, load = excel_library()
    try:
        with ZipFile(BytesIO(content)) as archive:
            entries = archive.infolist()
            if len(entries) > 128 or sum(entry.file_size for entry in entries) > 16 * 1024 * 1024:
                raise invalid('Excel展开内容过大')
            for entry in entries:
                if entry.flag_bits & 1 or entry.file_size > max(entry.compress_size, 1) * 200:
                    raise invalid('不支持加密或异常压缩文件')
                if 'vbaproject' in entry.filename.lower() or 'externallinks/' in entry.filename.lower():
                    raise invalid('不支持宏或外部链接')
        book = load(BytesIO(content), read_only=True, data_only=False, keep_links=False)
        try:
            sheet = book['汇报关系导入'] if '汇报关系导入' in book.sheetnames else book.worksheets[0]
            if (sheet.max_row or 0) > 501 or (sheet.max_column or 0) > 5:
                raise invalid('最多500行、5列')
            sheet.reset_dimensions()
            result = []
            for number, cells in enumerate(sheet.iter_rows(), 1):
                if number > 501 or len(cells) > 5:
                    raise invalid('最多500行、5列')
                values = []
                for cell in cells:
                    if cell.data_type == 'f':
                        raise invalid(f'第{number}行含公式，请粘贴为值')
                    value = cell.value
                    if isinstance(value, datetime):
                        value = value.date().isoformat()
                    elif isinstance(value, date):
                        value = value.isoformat()
                    values.append('' if value is None else str(value))
                result.append((number, values))
            return result
        finally:
            book.close()
    except ApiError:
        raise
    except Exception as exc:
        raise invalid('无法读取Excel，请使用有效的.xlsx文件') from exc
