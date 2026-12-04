// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// EXCEL-OPTIONS-20261201: Excel decode feeds the same preview and commit path as CSV.
import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, expect, it, vi } from "vitest"
import * as client from "../../client"
import { PositionDataImport, downloadPositionExcel } from "./PositionDataImport"

afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals() })

it("parses Excel on the server then previews normalized rows without writing", async () => {
  const fetch = vi.fn().mockResolvedValue(Response.json({ csv: "编号(code),名称(name),状态(status)\nJ1,测试职位,启用\n" }))
  vi.stubGlobal("fetch", fetch)
  const request = vi.spyOn(client, "apiRequest").mockResolvedValue({ total: 1, valid: 1, errors: [], committed: false })
  render(<PositionDataImport token="test" kind="jobs" onDone={() => undefined} />)
  fireEvent.click(screen.getByRole("button", { name: "导入 Excel/CSV" }))
  const file = new File(["synthetic"], "private-title.xlsx")
  fireEvent.change(screen.getByLabelText("选择Excel或CSV文件"), { target: { files: [file] } })
  await waitFor(() => expect(screen.getByRole("button", { name: "校验预览" })).not.toBeDisabled())
  expect(fetch).toHaveBeenCalledWith("/api/v1/workforce/position-excel/parse", expect.objectContaining({ body: file }))
  expect(screen.getByRole("button", { name: /确认导入/ })).toBeDisabled()
  fireEvent.click(screen.getByRole("button", { name: "校验预览" }))
  await waitFor(() => expect(request).toHaveBeenCalledWith("/api/v1/workforce/jobs/import", "test", {
    method: "POST", body: { rows: [{ code: "J1", name: "测试职位", status: "active" }], dry_run: true },
  }))
})

it("downloads a fresh dated Excel template with selected dimension", async () => {
  const download = vi.spyOn(client, "apiDownload").mockResolvedValue({ blob: new Blob(), filename: "template.xlsx" })
  vi.stubGlobal("URL", class extends URL {
    static createObjectURL = vi.fn(() => "blob:test")
    static revokeObjectURL = vi.fn()
  })
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined)
  await downloadPositionExcel("test", "job-dimensions", "2026-12-01", "CATEGORY")
  expect(download).toHaveBeenCalledWith("/api/v1/workforce/position-excel/template?kind=job-dimensions&effective_at=2026-12-01&dimension_type=CATEGORY", "test")
})
