// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

type Salary = {
  salary_min?: string | number | null
  salary_max?: string | number | null
  currency?: string | null
  salary_period?: string | null
}

// ATS：招聘表单用 K 录入；接口、存储和审批条件仍用原币单位。5 位 K 小数能保留原金额的分。
export function salaryInK(amount: Salary["salary_min"]) {
  return amount == null || amount === "" ? undefined : String(Number((Number(amount) / 1000).toFixed(5)))
}

export function salaryFromK(amount: Salary["salary_min"]) {
  return amount == null || amount === "" ? undefined : String(Number((Number(amount) * 1000).toFixed(2)))
}

export function salaryRangeLabel({ salary_min, salary_max, currency }: Salary) {
  if (salary_min == null || salary_max == null || !currency) return "—"
  const range = `${salaryInK(salary_min)}–${salaryInK(salary_max)}K`
  return currency === "CNY" ? range : `${range} ${currency}`
}

export function salaryPeriodLabel(period: Salary["salary_period"]) {
  return period === "year" ? "年" : period === "month" ? "月" : ""
}

export function salaryLabel(salary: Salary) {
  const range = salaryRangeLabel(salary)
  const period = salaryPeriodLabel(salary.salary_period)
  return range === "—" || !period ? range : `${range} / ${period}`
}
