// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { describe, expect, it } from "vitest"
import { normalizeImportValue } from "./importValues"
import { parseCsv } from "./features/organization/PositionDataImport"
import { csvToImportRows } from "./features/governance/csv"

describe("bilingual import values", () => {
  it.each([["职位类（序列）", "CATEGORY"], ["职位类(序列)", "CATEGORY"], ["序列", "CATEGORY"], ["category", "CATEGORY"], ["职位族", "FAMILY"], ["职务", "DUTY"], ["职级", "LEVEL"], ["职等", "GRADE"], ["职位子类", "SUBCATEGORY"], ["SEQUENCE", "SEQUENCE"]])("maps %s explicitly", (label, code) => {
    expect(normalizeImportValue("dimension_type", ` ${label} `, 2)).toBe(code)
    expect(normalizeImportValue("parent_dimension_type", label, 2)).toBe(code)
  })
  it("reads the reported Chinese category row without changing identifiers", () => {
    const rows = parseCsv("资料类型(dimension_type),编号(code),名称(name),上级资料类型(parent_dimension_type),上级资料编号(parent_dimension_code),状态(status),生效日期(effective_from)\n 职位类（序列）,ZWL2,高级管理,职位族,ZWZ1,,2026/11/30")
    expect(rows).toEqual([{ dimension_type: "CATEGORY", code: "ZWL2", name: "高级管理", parent_dimension_type: "FAMILY", parent_dimension_code: "ZWZ1", status: "", effective_from: "2026-11-30" }])
  })
  it("normalizes governance imports with the same rules", () => {
    expect(csvToImportRows("source_record_id,dimension_type,status,effective_from\n01,职级,启用,2026/1/2", ["dimension_type", "status", "effective_from"], ["dimension_type"])[0]).toEqual({ source_record_id: "01", data: { dimension_type: "LEVEL", status: "active", effective_from: "2026-01-02" } })
    expect(normalizeImportValue("status", "禁用", 2)).toBe("inactive")
    expect(normalizeImportValue("status", "ACTIVE", 2)).toBe("active")
    expect(normalizeImportValue("name", "启用", 2)).toBe("启用")
  })
  it.each(["2026/02/29", "2026-13-01", "2026/11-30", "2026-11-31", "not-date"])("rejects invalid date %s", value => {
    expect(() => normalizeImportValue("effective_from", value, 4)).toThrow("第 4 行生效日期")
  })
  it("accepts leap days but rejects unknown enums clearly", () => {
    expect(normalizeImportValue("effective_to", "2028/2/29", 2)).toBe("2028-02-29")
    expect(() => normalizeImportValue("dimension_type", "未知", 3)).toThrow("第 3 行资料类型")
    expect(() => normalizeImportValue("status", "未知", 3)).toThrow("第 3 行状态")
  })
  it("does not silently turn modern categories into legacy governance sequences", () => {
    for (const value of ["序列", "CATEGORY", "职位族"]) {
      expect(() => csvToImportRows(`source_record_id,dimension_type\n1,${value}`, ["dimension_type"], ["dimension_type"])).toThrow("职位基础资料")
    }
    expect(csvToImportRows("source_record_id,dimension_type\n1,旧序列", ["dimension_type"], ["dimension_type"])[0].data.dimension_type).toBe("SEQUENCE")
  })
})
