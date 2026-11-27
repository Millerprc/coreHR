// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { OrganizationExcelImport } from "./OrganizationExcelImport"

afterEach(() => vi.restoreAllMocks())

describe("OrganizationExcelImport", () => {
  it("downloads a real template blob with authentication", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(new Blob(["PK synthetic"])))
    vi.stubGlobal("fetch", fetchMock)
    const create = vi.fn().mockReturnValue("blob:synthetic-template")
    const revoke = vi.fn()
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: create, revokeObjectURL: revoke }))
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined)
    render(<OrganizationExcelImport token="synthetic-token" onDone={() => undefined} />)
    fireEvent.click(screen.getByRole("button", { name: "Excel导入" }))
    fireEvent.click(screen.getByRole("button", { name: "下载Excel模板" }))
    await waitFor(() => expect(click).toHaveBeenCalled())
    expect(fetchMock).toHaveBeenCalledWith("/api/v1/organization-excel/template", {
      headers: { Authorization: "Bearer synthetic-token" },
    })
    expect(create).toHaveBeenCalledWith(expect.any(Blob))
    expect(revoke).toHaveBeenCalledWith("blob:synthetic-template")
  })

  it("requires valid preview, resets on file change and commits the selected file", async () => {
    const onDone = vi.fn()
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(Response.json({ total: 1, valid: 0, errors: [{ row: 2, message: "上级不存在" }], committed: false }))
      .mockResolvedValueOnce(Response.json({ total: 1, valid: 1, errors: [], committed: false }))
      .mockResolvedValueOnce(Response.json({ total: 1, valid: 1, errors: [], committed: true }))
    vi.stubGlobal("fetch", fetchMock)
    render(<OrganizationExcelImport token="synthetic-token" onDone={onDone} />)
    fireEvent.click(screen.getByRole("button", { name: "Excel导入" }))
    const input = screen.getByLabelText("选择部门Excel文件")
    const first = new File(["synthetic"], "first.xlsx")
    fireEvent.change(input, { target: { files: [first] } })
    expect(screen.getByRole("button", { name: /确认导入/ })).toBeDisabled()
    fireEvent.click(screen.getByRole("button", { name: "校验预览" }))
    expect(await screen.findByText("上级不存在")).toBeInTheDocument()
    await waitFor(() => expect(screen.getByRole("button", { name: /确认导入/ })).toBeDisabled())
    const second = new File(["synthetic new"], "second.xlsx")
    fireEvent.change(input, { target: { files: [second] } })
    expect(screen.queryByText("上级不存在")).not.toBeInTheDocument()
    expect(screen.getByRole("button", { name: /确认导入/ })).toBeDisabled()
    fireEvent.click(screen.getByRole("button", { name: "校验预览" }))
    await waitFor(() => expect(screen.getByRole("button", { name: /确认导入/ })).toBeEnabled())
    await waitFor(() => expect(screen.getByRole("button", { name: /确认导入/ })).not.toHaveClass("ant-btn-loading"))
    fireEvent.click(screen.getByRole("button", { name: /确认导入/ }))
    await waitFor(() => expect(onDone).toHaveBeenCalledOnce())
    expect(fetchMock).toHaveBeenLastCalledWith("/api/v1/organization-excel/import?dry_run=false", expect.objectContaining({
      method: "POST", body: second,
    }))
  })
})
