# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""EXCEL-OPTIONS-20261201: dynamic position templates and bounded, read-only XLSX conversion."""
import csv
from datetime import date, datetime
from io import BytesIO, StringIO
from zipfile import ZipFile

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from hris.modules.workforce.models import JobDimension, JobDimensionVersion
from hris.modules.workforce.organization_excel_codec import excel_library, invalid
from hris.shared.excel_templates import add_dropdowns

TYPES = ('DUTY', 'FAMILY', 'CATEGORY', 'SUBCATEGORY', 'LEVEL', 'GRADE')
LABELS = {'code': '编号', 'name': '名称', 'duty_code': '职务编号', 'subclass_code': '职位子类编号',
          'grade_ranges': '职级职等区间', 'status': '状态', 'effective_from': '生效日期',
          'change_reason': '变更原因', 'notes': '备注', 'dimension_type': '资料类型',
          'parent_dimension_type': '上级资料类型', 'parent_dimension_code': '上级资料编号', 'sort_order': '排序'}
JOB_KEYS = ('code', 'name', 'duty_code', 'subclass_code', 'grade_ranges', 'status', 'effective_from', 'change_reason', 'notes')
DIM_KEYS = ('dimension_type', 'code', 'name', 'parent_dimension_type', 'parent_dimension_code', 'sort_order', 'status', 'effective_from', 'change_reason', 'notes')


async def template_options(db: AsyncSession, effective_at: date):
    # Select only code/name metadata; effective and enabled at the requested template date.
    rows = await db.execute(select(JobDimension.dimension_type, JobDimension.code, JobDimensionVersion.name)
        .join(JobDimensionVersion, JobDimension.id == JobDimensionVersion.dimension_id)
        .where(JobDimensionVersion.status == 'active', JobDimensionVersion.effective_from <= effective_at,
               or_(JobDimensionVersion.effective_to.is_(None), JobDimensionVersion.effective_to >= effective_at))
        .order_by(JobDimension.dimension_type, JobDimensionVersion.sort_order, JobDimension.code))
    return list(rows)


def template_bytes(kind: str, dimension_type: str | None, rows: list) -> bytes:
    if kind not in ('jobs', 'job-dimensions') or (kind == 'job-dimensions' and dimension_type not in TYPES):
        raise invalid('请选择有效的职位资料类型')
    Workbook, _ = excel_library()
    book = Workbook()
    sheet = book.active
    sheet.title = '导入数据'
    keys = JOB_KEYS if kind == 'jobs' else DIM_KEYS
    sheet.append([f'{LABELS[key]}({key})' for key in keys])
    sheet.freeze_panes = 'A2'
    options, labels = {}, {}
    mapping = {'duty_code': 'DUTY', 'subclass_code': 'SUBCATEGORY'} if kind == 'jobs' else {
        'parent_dimension_code': {'CATEGORY': 'FAMILY', 'SUBCATEGORY': 'CATEGORY'}.get(dimension_type)}
    for key, target in mapping.items():
        col = keys.index(key) + 1
        labels[col] = {code: name for dtype, code, name in rows if dtype == target}
        options[col] = list(labels[col])
    options[keys.index('status') + 1] = ['active', 'inactive']
    if kind == 'job-dimensions':
        options[1] = [dimension_type]
        parent = {'CATEGORY': 'FAMILY', 'SUBCATEGORY': 'CATEGORY'}.get(dimension_type)
        if parent:
            options[4] = [parent]
    for col in range(1, len(keys) + 1):
        from openpyxl.utils import get_column_letter
        sheet.column_dimensions[get_column_letter(col)].width = 34
        for number in range(2, 502):
            sheet.cell(number, col).number_format = '@'
    add_dropdowns(book, sheet, options, reference_labels=labels)
    notes = book.create_sheet('填写说明')
    notes.append(['下拉选项为下载时所选日期的已启用资料；资料变动后请重新下载。导入时重新校验。'])
    notes.append(['最多500行；保留双语表头。编号按文本填写，日期YYYY-MM-DD。旧CSV仍可导入。'])
    notes.append(['职级职等区间保留JSON多区间语法，不使用宏或伪多选。以下仅为语法，代码须使用实际职级职等。'])
    notes.append(['[{"level_code":"P7","grade_min_code":"MID","grade_max_code":"HIGH"}]'])
    for dtype, code, name in rows:
        if dtype in ('LEVEL', 'GRADE'):
            notes.append([dtype, code, name])
            for cell in notes[notes.max_row]:
                cell.data_type = 's'
    output = BytesIO()
    book.save(output)
    book.close()
    return output.getvalue()


def xlsx_to_csv(content: bytes) -> str:
    if not content or len(content) > 2 * 1024 * 1024:
        raise invalid('请选择非空且不超过2MiB的Excel文件')
    _, load = excel_library()
    try:
        with ZipFile(BytesIO(content)) as archive:
            entries = archive.infolist()
            if len(entries) > 128 or sum(e.file_size for e in entries) > 16 * 1024 * 1024:
                raise invalid('Excel展开内容过大')
            if any(e.flag_bits & 1 or e.file_size > max(e.compress_size, 1) * 200
                   or 'vbaproject' in e.filename.lower() or 'externallinks/' in e.filename.lower() for e in entries):
                raise invalid('不接受加密、异常压缩、宏或外部链接文件')
        book = load(BytesIO(content), read_only=True, data_only=False, keep_links=False)
        try:
            sheet = book['导入数据']
            if (sheet.max_row or 0) > 501 or (sheet.max_column or 0) > 11:
                raise invalid('最多500行、11列')
            sheet.reset_dimensions()
            output = StringIO(newline='')
            writer = csv.writer(output)
            width = 0
            for index, cells in enumerate(sheet.iter_rows(), 1):
                if index > 501 or len(cells) > 11:
                    raise invalid('最多500行、11列')
                if index == 1:
                    width = len(cells)
                if any(c.data_type == 'f' for c in cells):
                    raise invalid(f'第{index}行含公式，请粘贴为值')
                values = []
                for cell in cells:
                    value = cell.value
                    if isinstance(value, datetime):
                        value = value.date()
                    text = value.isoformat() if isinstance(value, date) else str(value) if value is not None else ''
                    if len(text) > 10000:
                        raise invalid(f'第{index}行内容过长')
                    values.append(text)
                if any(values):
                    writer.writerow(values + [''] * max(0, width - len(values)))
            return output.getvalue()
        finally:
            book.close()
    except Exception as exc:
        from hris.core.errors import ApiError
        if isinstance(exc, ApiError):
            raise
        raise invalid('无法读取Excel，请保留导入数据工作表并使用有效xlsx文件') from exc
