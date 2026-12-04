// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// IMPORT-HEADERS-20261130: display bilingual headers without changing API field keys.
const labels: Readonly<Record<string, string>> = {
  source_record_id: "来源记录ID", code: "编号", name: "名称",
  english_name: "英文名称", description: "描述", dictionary_code: "字典编号",
  parent_item_code: "上级字典项编号", sort_order: "排序", registered_name: "注册名称",
  country_code: "国家代码", registration_number: "注册登记号",
  effective_from: "生效日期", effective_to: "失效日期", status: "状态",
  job_code: "职位编号", job_name: "职位名称", level_code: "职级编号",
  grade_code: "职等编号", class_code: "职类编号", sequence_code: "序列编号",
  source_job_id: "来源职位ID", notes: "备注", change_reason: "变更原因",
  dimension_type: "资料类型", dimension_code: "资料编号", dimension_name: "资料名称",
  parent_dimension_type: "上级资料类型", parent_dimension_code: "上级资料编号",
  organization_code: "组织编号", organization_type_code: "部门类型代码", parent_code: "上级部门编号",
  employee_number: "工号", legal_name: "姓名", display_name: "显示姓名", former_name: "曾用名",
  duty_code: "职务编号", subclass_code: "职位子类编号", grade_ranges: "职级职等区间",
}

export function bilingualHeader(key: string): string {
  return Object.hasOwn(labels, key) ? `${labels[key]}(${key})` : key
}

export function normalizeImportHeader(header: string): string {
  const value = header.trim()
  const match = /^(.+)\(\s*([a-z_]+)\s*\)$/.exec(value)
  // Only registered label/key pairs are aliases; unknown columns remain rejected by callers.
  return match && Object.hasOwn(labels, match[2]) && labels[match[2]] === match[1].trim()
    ? match[2] : value
}

export function csvTemplate(columns: readonly string[]): string {
  return `${columns.map(bilingualHeader).join(",")}\r\n`
}
