// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { positionApi } from "./position-api"
import type {
  GradeRange,
  PositionDimension,
  PositionDimensionType,
} from "./position-api"
// Requirement: WFC-POSITION-R20261118 — 序列合并为职位类；旧字段仅保留读取兼容。
export const dimensionLabels: Record<PositionDimensionType, string> = {
  DUTY: "职务",
  FAMILY: "职位族",
  CATEGORY: "职位类（序列）",
  SUBCATEGORY: "职位子类",
  LEVEL: "职级",
  GRADE: "职等",
  SEQUENCE: "旧序列",
  CLASS: "旧职类",
}
export const editableTypes: PositionDimensionType[] = [
  "DUTY",
  "FAMILY",
  "CATEGORY",
  "SUBCATEGORY",
  "LEVEL",
  "GRADE",
]
export const parentType = (
  type: PositionDimensionType,
): PositionDimensionType | undefined =>
  type === "CATEGORY"
    ? "FAMILY"
    : type === "SUBCATEGORY"
      ? "CATEGORY"
      : undefined
export function today() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`
}
export function nextDate(date: string) {
  const d = new Date(`${date}T12:00:00`)
  d.setDate(d.getDate() + 1)
  const next = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`
  return next > today() ? next : today()
}
export async function allDimensions(
  token: string,
  effectiveAt: string,
): Promise<PositionDimension[]> {
  const result: PositionDimension[] = []
  for (;;) {
    const page = await positionApi.dimensions(token, {
      effectiveAt,
      offset: result.length,
      limit: 500,
    })
    result.push(...page.items)
    if (result.length >= page.total) return result
    if (!page.items.length) throw new Error("基础资料分页不完整，请重试")
  }
}
export function validateRanges(
  ranges: readonly GradeRange[],
  ds: readonly PositionDimension[],
): string | null {
  if (!ranges.length) return "至少配置一个职级区间"
  const rank = (code: string) =>
    ds.find((d) => d.dimension_type === "GRADE" && d.code === code)?.sort_order
  for (let i = 0; i < ranges.length; i++) {
    const r = ranges[i],
      lo = rank(r.grade_min_code),
      hi = rank(r.grade_max_code)
    if (!r.level_code || lo === undefined || hi === undefined)
      return "请完整选择职级及职等区间"
    if (lo > hi) return "职等下限不能高于上限"
    if (
      ranges
        .slice(0, i)
        .some(
          (o) =>
            o.level_code === r.level_code &&
            (rank(o.grade_min_code) ?? Infinity) <= hi &&
            (rank(o.grade_max_code) ?? -Infinity) >= lo,
        )
    )
      return "同一职级的区间不能重复或重叠"
  }
  return null
}
