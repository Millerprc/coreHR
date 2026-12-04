// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { fireEvent, render, screen, within } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { GovernanceWorkspace } from "./GovernanceWorkspace"
import { governanceApi } from "./api"


const batch = {
  id: "10000000-0000-0000-0000-000000000099",
  entity_type: "dictionary_item",
  source_system: "synthetic_ehr",
  source_table: "synthetic_dictionary_items",
  file_name: "synthetic.csv",
  idempotency_key: "20000000-0000-0000-0000-000000000099",
  status: "validated_with_errors",
  total_rows: 3,
  valid_rows: 2,
  rejected_rows: 1,
  imported_rows: 0,
  skipped_rows: 0,
  created_by: "30000000-0000-0000-0000-000000000099",
  executed_at: null,
  created_at: "2026-08-09T00:00:00Z",
  updated_at: "2026-08-09T00:00:00Z",
}


describe("GovernanceWorkspace", () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const path = String(input)
      if (path.endsWith(`/import-batches/${batch.id}`)) {
        return Response.json({
          ...batch,
          rows: [
            {
              id: "row-1",
              row_number: 1,
              source_record_id: "synthetic-1",
              status: "rejected",
              errors: [{ code: "ROW_SCHEMA_INVALID", field: "code", message: "代码格式错误" }],
              target_type: null,
              target_id: null,
            },
          ],
        })
      }
      if (path.includes("/import-templates/")) {
        return Response.json({
          entity_type: "dictionary_item",
          columns: ["dictionary_code", "code", "name", "sort_order"],
          required_columns: ["dictionary_code", "code", "name"],
        })
      }
      return Response.json({ items: [batch], total: 1, limit: 50, offset: 0 })
    }))
  })

  it("shows import batches and rejected row details", async () => {
    render(<GovernanceWorkspace token="synthetic-token" canAdmin />)

    expect(await screen.findByRole("heading", { name: "数据治理" })).toBeInTheDocument()
    expect(await screen.findByText("synthetic_dictionary_items")).toBeInTheDocument()
    expect(screen.getByText("1 条拒绝")).toBeInTheDocument()

    fireEvent.click(screen.getByRole("button", { name: "查看" }))
    expect(await screen.findByText(/代码格式错误/)).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "执行通过行" })).toBeInTheDocument()
  })

  it("opens a non-technical CSV import form", async () => {
    render(<GovernanceWorkspace token="synthetic-token" canAdmin />)
    await screen.findByText("synthetic_dictionary_items")

    fireEvent.click(screen.getByRole("button", { name: "新建导入批次" }))
    expect(screen.getByRole("dialog", { name: "新建主数据导入" })).toBeInTheDocument()
    expect(screen.getByText(/人员基础档案仅接收工号、法定姓名/)).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "下载Excel模板" })).toBeInTheDocument()
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "主数据类型" }))
    fireEvent.click(await screen.findByText("组织历史版本"))
    await vi.waitFor(() => {
      expect(fetch).toHaveBeenCalledWith(
        "/api/v1/governance/import-templates/organization_version",
        expect.objectContaining({
          headers: expect.objectContaining({ Authorization: "Bearer synthetic-token" }),
        }),
      )
    })
  })

  it("EXCEL-OPTIONS-20261201 reads Excel through the bounded API and keeps CSV compatible", async () => {
    vi.spyOn(governanceApi, "readExcel").mockResolvedValue("source_record_id,dictionary_code,code,name\nsource1,TYPE,A,测试\n")
    render(<GovernanceWorkspace token="synthetic-token" canAdmin />)
    await screen.findByText("synthetic_dictionary_items")
    fireEvent.click(screen.getByRole("button", { name: "新建导入批次" }))
    await vi.waitFor(() => expect(screen.getByRole("button", { name: "下载Excel模板" })).toBeEnabled())
    const input = screen.getByLabelText("选择填写后的Excel或CSV文件")
    fireEvent.change(input, { target: { files: [new File(["synthetic"], "sample.xlsx")] } })
    expect(await screen.findByText("已读取 1 行：sample.xlsx")).toBeInTheDocument()
    expect(governanceApi.readExcel).toHaveBeenCalledWith("synthetic-token", "dictionary_item", expect.any(File))
    const csvFile = new File(["source_record_id,dictionary_code,code,name\ns2,TYPE,B,测试2\n"], "old.csv")
    Object.defineProperty(csvFile, "text", { value: async () => "source_record_id,dictionary_code,code,name\ns2,TYPE,B,测试2\n" })
    fireEvent.change(input, { target: { files: [csvFile] } })
    expect(await screen.findByText("已读取 1 行：old.csv")).toBeInTheDocument()
    expect(governanceApi.readExcel).toHaveBeenCalledTimes(1)
  })

  it("opens a current non-sensitive master data export form", async () => {
    render(<GovernanceWorkspace token="synthetic-token" canAdmin />)
    await screen.findByText("synthetic_dictionary_items")

    fireEvent.click(screen.getByRole("button", { name: "导出当前主数据" }))
    expect(screen.getByRole("button", { name: "下载CSV" })).toBeInTheDocument()
    expect(screen.getByText("只导出当前有效的非敏感主数据")).toBeInTheDocument()
    expect(screen.getByText(/不包含人员、证件、薪酬或联系方式/)).toBeInTheDocument()
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "主数据类型" }))
    const listbox = await screen.findByRole("listbox")
    expect(within(listbox).getByRole("option", { name: /^组织$/ })).toBeInTheDocument()
    expect(within(listbox).queryByRole("option", { name: "组织历史版本" })).not.toBeInTheDocument()
  })
})
