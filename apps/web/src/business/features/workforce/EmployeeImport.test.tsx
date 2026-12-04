// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
// UI-BUTTON-20261201: 导入成功反馈保留且通过浮层展示，不挤占工具栏。
import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { EmployeeImport } from "./EmployeeImport"

const valid = { total: 1, valid: 1, errors: [], committed: false }
function choose(name = "员工.csv") {
  fireEvent.change(screen.getByLabelText("选择员工导入文件"), {
    target: { files: [new File(["员工编码,员工姓名\n990001,合成人员"], name, { type: "text/csv" })] },
  })
}
function open(onDone = vi.fn()) {
  render(<EmployeeImport token="test-token" onDone={onDone} />)
  fireEvent.click(screen.getByRole("button", { name: "导入员工" }))
  return onDone
}
beforeEach(() => { vi.restoreAllMocks(); vi.stubGlobal("fetch", vi.fn()) })

describe("EmployeeImport", () => {
  it("EXCEL-OPTIONS-20261201 accepts Excel files without exposing the local filename", async () => {
    vi.mocked(fetch).mockResolvedValue(Response.json(valid))
    open(); choose("私有公司名.xlsx")
    fireEvent.click(screen.getByRole("button", { name: "校验预览" }))
    await waitFor(() => expect(screen.getByRole("button", { name: "确认导入" })).toBeEnabled())
    expect(fetch).toHaveBeenCalledWith("/api/v1/employee-import/import?dry_run=true", expect.any(Object))
  })
  it("requires explicit preview and confirmation, then refreshes", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(Response.json(valid))
      .mockResolvedValueOnce(Response.json({ ...valid, committed: true }))
    const onDone = open()
    choose()
    expect(fetch).not.toHaveBeenCalled()
    expect(screen.getByRole("button", { name: "确认导入" })).toBeDisabled()
    fireEvent.click(screen.getByRole("button", { name: "校验预览" }))
    await waitFor(() => expect(screen.getByRole("button", { name: "确认导入" })).toBeEnabled())
    expect(fetch).toHaveBeenCalledTimes(1)
    expect(fetch).toHaveBeenLastCalledWith("/api/v1/employee-import/import?dry_run=true", expect.objectContaining({
      method: "POST", headers: { Authorization: "Bearer test-token", "Content-Type": "application/octet-stream" }, body: expect.any(File),
    }))
    fireEvent.click(screen.getByRole("button", { name: "确认导入" }))
    const success = await screen.findByText("已成功导入 1 名员工")
    expect(success).toBeInTheDocument()
    expect(success.closest(".ant-message")).not.toBeNull()
    expect(success.closest(".ant-alert")).toBeNull()
    expect(onDone).toHaveBeenCalledTimes(1)
    expect(fetch).toHaveBeenLastCalledWith("/api/v1/employee-import/import?dry_run=false", expect.any(Object))
  })

  it("changing file invalidates successful preview and never uploads automatically", async () => {
    vi.mocked(fetch).mockResolvedValue(Response.json(valid))
    open(); choose()
    fireEvent.click(screen.getByRole("button", { name: "校验预览" }))
    await waitFor(() => expect(screen.getByRole("button", { name: "确认导入" })).toBeEnabled())
    choose("第二份.csv")
    expect(screen.getByRole("button", { name: "确认导入" })).toBeDisabled()
    expect(fetch).toHaveBeenCalledTimes(1)
  })

  it("shows row and field errors and disallows confirmation", async () => {
    vi.mocked(fetch).mockResolvedValue(Response.json({ total: 1, valid: 0, committed: false,
      errors: [{ row: 2, field: "employee_number", message: "工号须为6位数字" },
        { row: 3, field: "legal_entity", message: "请填写法人公司" }] }))
    open(); choose()
    fireEvent.click(screen.getByRole("button", { name: "校验预览" }))
    expect(await screen.findByText("工号须为6位数字")).toBeInTheDocument()
    expect(screen.getByRole("cell", { name: "2" })).toBeInTheDocument()
    expect(screen.getByRole("cell", { name: "员工编码" })).toBeInTheDocument()
    expect(screen.getByRole("cell", { name: "劳动关系法人公司" })).toBeInTheDocument()
    expect(screen.queryByText("employee_number")).not.toBeInTheDocument()
    expect(screen.getByRole("button", { name: "确认导入" })).toBeDisabled()
  })

  it("clears preview on failed commit and blocks repeated requests while busy", async () => {
    let resolveRequest!: (response: Response) => void
    vi.mocked(fetch).mockResolvedValueOnce(Response.json(valid)).mockImplementationOnce(() => new Promise((resolve) => { resolveRequest = resolve }))
    open(); choose()
    fireEvent.click(screen.getByRole("button", { name: "校验预览" }))
    await waitFor(() => expect(screen.getByRole("button", { name: "确认导入" })).toBeEnabled())
    fireEvent.click(screen.getByRole("button", { name: "确认导入" }))
    expect(screen.getByRole("button", { name: /取\s*消/ })).toBeDisabled()
    expect(screen.getByLabelText("选择员工导入文件")).toBeDisabled()
    fireEvent.click(screen.getByRole("button", { name: "确认导入" }))
    expect(fetch).toHaveBeenCalledTimes(2)
    resolveRequest(Response.json({ message: "工号已存在" }, { status: 409 }))
    expect(await screen.findByText("工号已存在")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "确认导入" })).toBeDisabled()
  })

  it("rejects invalid files locally", () => {
    open(); choose("员工.xls")
    expect(screen.getByText(/职级与职等须同时填写或同时留空/)).toBeInTheDocument()
    expect(screen.getByText("请选择非空且不超过4MiB的.xlsx或.csv文件")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "校验预览" })).toBeDisabled()
    expect(fetch).not.toHaveBeenCalled()
  })

  it("downloads authenticated Excel template without importing", async () => {
    vi.mocked(fetch).mockResolvedValue(new Response("员工编码(employee_number),员工姓名(legal_name)"))
    const createUrl = vi.fn(() => "blob:template")
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: createUrl, revokeObjectURL: vi.fn() }))
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined)
    open()
    fireEvent.click(screen.getByRole("button", { name: "下载Excel模板" }))
    await waitFor(() => expect(click).toHaveBeenCalled())
    expect(fetch).toHaveBeenCalledExactlyOnceWith("/api/v1/employee-import/template", { headers: { Authorization: "Bearer test-token" } })
    expect(createUrl).toHaveBeenCalled()
  })
})
