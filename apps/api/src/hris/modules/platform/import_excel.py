# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""EXCEL-OPTIONS-20261201: governance templates and bounded in-memory Excel reading."""
import csv
from datetime import date, datetime
from io import BytesIO, StringIO
from zipfile import ZipFile
from uuid import UUID

from sqlalchemy import select, or_

from hris.core.errors import ApiError
from hris.modules.platform.models import DataDictionary, DataDictionaryItem
from hris.modules.workforce.models import OrganizationType, JobDimension, JobDimensionVersion, JobCatalog, JobCatalogVersion
from hris.modules.workforce.organization_excel_codec import excel_library
from hris.modules.workforce.organization_service import OrganizationService
from hris.shared.excel_templates import add_dropdowns

LABELS = dict(zip(
    'source_record_id code name english_name description dictionary_code parent_item_code sort_order registered_name country_code registration_number effective_from effective_to status job_code job_name level_code grade_code class_code sequence_code source_job_id notes change_reason dimension_type dimension_code dimension_name parent_dimension_type parent_dimension_code organization_code organization_type_code parent_code employee_number legal_name display_name former_name'.split(),
    '来源记录ID 编号 名称 英文名称 描述 字典编号 上级字典项编号 排序 注册名称 国家代码 注册登记号 生效日期 失效日期 状态 职位编号 职位名称 职级编号 职等编号 职类编号 序列编号 来源职位ID 备注 变更原因 资料类型 资料编号 资料名称 上级资料类型 上级资料编号 组织编号 部门类型代码 上级部门编号 工号 姓名 显示姓名 曾用名'.split(),
))
MAX_FILE = 4 * 1024 * 1024


def invalid(message):
    return ApiError(status_code=422, code='GOVERNANCE_EXCEL_INVALID', message=message)


async def template_options(db, columns, actor_id: UUID, trace_id: str, entity_type: str):
    options = {}
    if 'status' in columns:
        options['status'] = ['active', 'inactive']
    for field in ('dimension_type', 'parent_dimension_type'):
        if field in columns:
            options[field] = ['LEVEL', 'GRADE', 'CLASS', 'SEQUENCE']
    queries = {
        'dictionary_code': select(DataDictionary.code).where(DataDictionary.is_active.is_(True)),
        'parent_item_code': select(DataDictionaryItem.code).join(DataDictionary).where(DataDictionaryItem.is_active.is_(True), DataDictionary.is_active.is_(True)),
        'organization_type_code': select(OrganizationType.code).where(OrganizationType.is_active.is_(True)),
    }
    for key, query in queries.items():
        if key in columns:
            options[key] = sorted(set((await db.scalars(query)).all()))
    org_service = OrganizationService(db, actor_id=actor_id, trace_id=trace_id)
    today = org_service.business_date()
    if 'parent_code' in columns or 'organization_code' in columns:
        organizations = sorted(await org_service.template_organization_options())
        for key in ('parent_code', 'organization_code'):
            if key in columns:
                options[key] = organizations
    for field, kind in [('level_code', 'LEVEL'), ('grade_code', 'GRADE'), ('class_code', 'CLASS'), ('sequence_code', 'SEQUENCE'), ('parent_dimension_code', None)]:
        if field not in columns:
            continue
        query = select(JobDimension.code).join(JobDimensionVersion).where(JobDimensionVersion.status == 'active', JobDimensionVersion.effective_from <= today, or_(JobDimensionVersion.effective_to.is_(None), JobDimensionVersion.effective_to >= today))
        query = query.where(JobDimension.dimension_type == kind) if kind else query.where(JobDimension.dimension_type.in_(['LEVEL', 'GRADE', 'CLASS', 'SEQUENCE']))
        options[field] = sorted(set((await db.scalars(query)).all()))
    if entity_type == 'job_dimension_version':
        options['dimension_code'] = options.get('parent_dimension_code', [])
    if entity_type == 'job_version':
        query = select(JobCatalog.code).join(JobCatalogVersion).where(JobCatalogVersion.status == 'active', JobCatalogVersion.effective_from <= today, or_(JobCatalogVersion.effective_to.is_(None), JobCatalogVersion.effective_to >= today))
        options['job_code'] = sorted(set((await db.scalars(query)).all()))
    return options


def template_bytes(columns, options, entity_type=''):
    Workbook, _ = excel_library()
    book = Workbook()
    sheet = book.active
    sheet.title = '数据导入'
    keys = ['source_record_id', *columns]
    sheet.append([f'{LABELS[key]}({key})' for key in keys])
    sheet.freeze_panes = 'A2'
    for index in range(1, len(keys) + 1):
        from openpyxl.utils import get_column_letter
        sheet.column_dimensions[get_column_letter(index)].width = 30
        for row in range(2, 502):
            sheet.cell(row, index).number_format = '@'
    # EXCEL-OPTIONS-20261201: version targets are editable objects, not active-only references.
    # Permit inactive/future codes for reactivation; existing service validates the target.
    target_key = {'job_version': 'job_code', 'job_dimension_version': 'dimension_code', 'organization_version': 'organization_code'}.get(entity_type)
    suggested = {'parent_code', 'parent_item_code', target_key}
    add_dropdowns(book, sheet, {keys.index(key) + 1: values for key, values in options.items()},
                  allow_other_columns={keys.index(key) + 1 for key in suggested if key in keys})
    notes = book.create_sheet('填写说明')
    for value in ['Excel最多500行、4MiB；兼容原CSV导入。所有表头支持中文、英文和中文(english)。',
                  '选项是下载时快照，新增或停用资料后请重新下载。关联组合、生效日期仍在预检和执行时校验。',
                  '父级可以填写同一批次新建编号；字典项父级、资料父级须属于正确分类，下拉不代替关联校验。',
                  '版本维护的目标编号可手填停用或未来生效对象；下拉仅为当前启用对象建议，最终以原服务校验为准。',
                  '数据治理保留旧职级体系；新版职位族/类/子类请到职位基础资料维护。']:
        notes.append([value])
    output = BytesIO()
    book.save(output)
    book.close()
    return output.getvalue()


def excel_to_csv(content, columns):
    if not content or len(content) > MAX_FILE:
        raise invalid('请选择非空且不超过4MiB的.xlsx文件')
    _, load = excel_library()
    try:
        with ZipFile(BytesIO(content)) as archive:
            entries = archive.infolist()
            if len(entries) > 128 or sum(e.file_size for e in entries) > 16 * 1024 * 1024:
                raise invalid('Excel展开内容过大')
            for entry in entries:
                if entry.flag_bits & 1 or entry.file_size > max(entry.compress_size, 1) * 200 or 'vbaproject' in entry.filename.lower() or 'externallinks/' in entry.filename.lower():
                    raise invalid('不支持宏、外部链接、加密或异常压缩文件')
        book = load(BytesIO(content), read_only=True, data_only=False, keep_links=False)
        try:
            if '数据导入' not in book.sheetnames:
                raise invalid('请保留数据导入工作表')
            sheet = book['数据导入']
            sheet.reset_dimensions()
            output = StringIO(newline='')
            writer = csv.writer(output)
            for number, cells in enumerate(sheet.iter_rows(), 1):
                if number > 501 or len(cells) > len(columns) + 1:
                    raise invalid('Excel最多500行，列数不能超过模板')
                values = []
                for cell in cells:
                    if cell.data_type == 'f':
                        raise invalid(f'第{number}行含公式，请粘贴为值')
                    value = cell.value
                    if isinstance(value, datetime):
                        value = value.date().isoformat()
                    elif isinstance(value, date):
                        value = value.isoformat()
                    value = '' if value is None else str(value)
                    if len(value) > 10000:
                        raise invalid(f'第{number}行单元格过长')
                    if number == 1:
                        for key in ['source_record_id', *columns]:
                            if value == LABELS[key]:
                                value = key
                                break
                    values.append(value)
                if any(values):
                    writer.writerow(values)
            return output.getvalue()
        finally:
            book.close()
    except ApiError:
        raise
    except Exception as exc:
        raise invalid('无法读取Excel，请使用有效的.xlsx模板') from exc
