// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { describe, expect, it } from "vitest"
import { bilingualHeader, csvTemplate, normalizeImportHeader } from "./importHeaders"
import { csvToImportRows } from "./features/governance/csv"
import { parseCsv } from "./features/organization/PositionDataImport"

describe("bilingual import headers", () => {
  it("writes Chinese labels with stable English keys", () => {
    expect(csvTemplate(["code", "name", "effective_from"])).toBe("编号(code),名称(name),生效日期(effective_from)\r\n")
    expect(bilingualHeader("unknown")).toBe("unknown")
    expect(normalizeImportHeader("名称( name )")).toBe("name")
    expect(normalizeImportHeader("错误名称(code)")).toBe("错误名称(code)")
  })
  it("round trips downloaded governance headers and preserves legacy English", () => {
    for (const header of [csvTemplate(["source_record_id", "code", "name"]), "source_record_id,code,name\r\n"]) {
      expect(csvToImportRows(header + "1,A,合成名称", ["code", "name"], ["code", "name"])).toEqual([
        { source_record_id: "1", data: { code: "A", name: "合成名称" } },
      ])
    }
  })
  it("normalizes position headers and rejects alias duplicates", () => {
    expect(parseCsv(csvTemplate(["code", "name", "duty_code"]) + "A,职位,EXPERT")).toEqual([
      { code: "A", name: "职位", duty_code: "EXPERT" },
    ])
    expect(() => parseCsv("code,编号(code)\nA,B")).toThrow("重复")
    expect(() => csvToImportRows("source_record_id,code,编号(code)\n1,A,B", ["code"], ["code"])).toThrow("重复")
  })
  it("does not treat arbitrary bracket text as a permitted field", () => {
    expect(() => csvToImportRows("来源记录ID(source_record_id),错误名称(code)\n1,A", ["code"], ["code"])).toThrow("不支持的列")
  })
})
