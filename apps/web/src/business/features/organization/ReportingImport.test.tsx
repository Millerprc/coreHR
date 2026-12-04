// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// REPORTING-IMPORT-20261201: Preview gates writes; file changes invalidate previous validation.
import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { ReportingImport } from "./ReportingImport"

const valid = { total_rows: 1, valid_rows: 1, imported_rows: 0, errors: [] }
function choose(name = "汇报关系.csv") {
  fireEvent.change(screen.getByLabelText("选择汇报关系文件"), {
    target: { files: [new File(["synthetic"], name)] },
  })
}
function open() {
  const onDone = vi.fn()
  render(<ReportingImport token="test-token" onDone={onDone} />)
  fireEvent.click(screen.getByRole("button", { name: "导入汇报关系" }))
  return onDone
}
beforeEach(() => { vi.restoreAllMocks(); vi.stubGlobal("fetch", vi.fn()) })

describe("ReportingImport", () => {
  it("requires preview before file confirmation and refreshes on success", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(Response.json(valid))
      .mockResolvedValueOnce(Response.json({ ...valid, imported_rows: 1 }))
    const onDone = open(); choose("张三的汇报关系.csv")
    expect(fetch).not.toHaveBeenCalled()
    expect(screen.getByRole("button", { name: "确认导入" })).toBeDisabled()
    fireEvent.click(screen.getByRole("button", { name: "校验预览" }))
    await waitFor(() => expect(screen.getByRole("button", { name: "确认导入" })).toBeEnabled())
    expect(fetch).toHaveBeenLastCalledWith("/api/v1/workforce/reporting-relations/import-preview?filename=reporting-import.csv", {
      method: "POST", headers: { Authorization: "Bearer test-token", "Content-Type": "application/octet-stream" }, body: expect.any(File),
    })
    fireEvent.click(screen.getByRole("button", { name: "确认导入" }))
    expect(await screen.findByText("已成功导入 1 条汇报关系")).toBeInTheDocument()
    expect(onDone).toHaveBeenCalledTimes(1)
    expect(fetch).toHaveBeenLastCalledWith("/api/v1/workforce/reporting-relations/import-confirm?filename=reporting-import.csv", expect.any(Object))
    for (const [url] of vi.mocked(fetch).mock.calls) {
      expect(decodeURIComponent(String(url))).not.toContain("张三")
    }
  })
  it("accepts xlsx and resets validation on changing file", async () => {
    vi.mocked(fetch).mockResolvedValue(Response.json(valid))
    open(); choose("汇报关系.xlsx")
    fireEvent.click(screen.getByRole("button", { name: "校验预览" }))
    await waitFor(() => expect(screen.getByRole("button", { name: "确认导入" })).toBeEnabled())
    expect(fetch).toHaveBeenLastCalledWith("/api/v1/workforce/reporting-relations/import-preview?filename=reporting-import.xlsx", expect.any(Object))
    choose("新的.csv")
    expect(screen.getByRole("button", { name: "确认导入" })).toBeDisabled()
    expect(fetch).toHaveBeenCalledTimes(1)
  })
  it("displays Chinese field and row errors and prevents confirmation", async () => {
    vi.mocked(fetch).mockResolvedValue(Response.json({ ...valid, valid_rows: 0,
      errors: [{ row: 2, field: "上级工号", message: "找不到该工号对应人员" }] }))
    open(); choose()
    fireEvent.click(screen.getByRole("button", { name: "校验预览" }))
    expect(await screen.findByRole("cell", { name: "上级工号" })).toBeInTheDocument()
    expect(screen.getByRole("cell", { name: "2" })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "确认导入" })).toBeDisabled()
  })
  it("locks repeated requests and invalidates preview after failed commit", async () => {
    let resolve!: (response: Response) => void
    vi.mocked(fetch).mockResolvedValueOnce(Response.json(valid))
      .mockImplementationOnce(() => new Promise((done) => { resolve = done }))
    open(); choose()
    fireEvent.click(screen.getByRole("button", { name: "校验预览" }))
    await waitFor(() => expect(screen.getByRole("button", { name: "确认导入" })).toBeEnabled())
    fireEvent.click(screen.getByRole("button", { name: "确认导入" }))
    fireEvent.click(screen.getByRole("button", { name: "确认导入" }))
    expect(fetch).toHaveBeenCalledTimes(2)
    expect(screen.getByLabelText("选择汇报关系文件")).toBeDisabled()
    expect(screen.getByRole("button", { name: /取\s*消/ })).toBeDisabled()
    resolve(Response.json({ message: "关系已存在" }, { status: 409 }))
    expect(await screen.findByText("关系已存在")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "确认导入" })).toBeDisabled()
  })
  it("rejects unsupported and empty files before sending", () => {
    open(); choose("关系.xls")
    expect(screen.getByRole("button", { name: "校验预览" })).toBeDisabled()
    expect(screen.getByText(/请选择非空且不超过4MiB/)).toBeInTheDocument()
    expect(fetch).not.toHaveBeenCalled()
  })
  it("downloads authenticated Excel template", async () => {
    vi.mocked(fetch).mockResolvedValue(new Response("synthetic workbook"))
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: vi.fn(() => "blob:test"), revokeObjectURL: vi.fn() }))
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined)
    open(); fireEvent.click(screen.getByRole("button", { name: "下载Excel模板" }))
    await waitFor(() => expect(click).toHaveBeenCalled())
    expect(fetch).toHaveBeenCalledWith("/api/v1/workforce/reporting-relations/import-template", {
      headers: { Authorization: "Bearer test-token" },
    })
  })
})
