// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// IMPORT-VALUES-20261130: accept display labels as well as API enum values.
// Never translate identifiers or free text, or infer parent records from names.
const dimensions: Readonly<Record<string, string>> = {
  职务: "DUTY", 职位族: "FAMILY", 职位类: "CATEGORY", 序列: "CATEGORY",
  "职位类（序列）": "CATEGORY", "职位类(序列)": "CATEGORY",
  职位子类: "SUBCATEGORY", 职级: "LEVEL", 职等: "GRADE",
  旧序列: "SEQUENCE", 旧职类: "CLASS",
}
const dimensionCodes = new Set(["DUTY", "FAMILY", "CATEGORY", "SUBCATEGORY", "LEVEL", "GRADE", "SEQUENCE", "CLASS"])
const statuses: Readonly<Record<string, string>> = {
  启用: "active", 已启用: "active", 禁用: "inactive", 已禁用: "inactive", 停用: "inactive", 已停用: "inactive",
}

export function normalizeImportValue(field: string, raw: string, row: number): string {
  const value = raw.trim()
  if (!value) return value
  if (field === "dimension_type" || field === "parent_dimension_type") {
    if (Object.hasOwn(dimensions, value)) return dimensions[value]
    if (dimensionCodes.has(value.toUpperCase())) return value.toUpperCase()
    throw new Error(`第 ${row} 行${field === "dimension_type" ? "资料类型" : "上级资料类型"}“${value}”不支持，请填写职务、职位族、职位类（序列）、职位子类、职级、职等或对应英文代码`)
  }
  if (field === "status") {
    if (Object.hasOwn(statuses, value)) return statuses[value]
    if (["active", "inactive"].includes(value.toLowerCase())) return value.toLowerCase()
    throw new Error(`第 ${row} 行状态“${value}”不支持，请填写启用/禁用或active/inactive`)
  }
  if (field === "effective_from" || field === "effective_to") {
    const match = /^(\d{4})([-/])(\d{1,2})\2(\d{1,2})$/.exec(value)
    if (match) {
      const year = Number(match[1]), month = Number(match[3]), day = Number(match[4])
      const leap = year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0)
      const days = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
      if (year >= 1 && month >= 1 && month <= 12 && day >= 1 && day <= days[month - 1])
        return `${match[1]}-${match[3].padStart(2, "0")}-${match[4].padStart(2, "0")}`
    }
    throw new Error(`第 ${row} 行${field === "effective_from" ? "生效日期" : "失效日期"}“${value}”无效，请填写YYYY-MM-DD或YYYY/MM/DD`)
  }
  return value
}
