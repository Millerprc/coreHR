// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { OrganizationTypeMaintenance } from "./OrganizationTypeMaintenance"

describe("部门类型维护", () => {
  afterEach(() => vi.unstubAllGlobals())
  // ORG-TYPE-CODE-20261118: preserve mixed-case identifiers such as the reported Corp001.
  it.each(["QA_TYPE", "Corp001", "corp_001"])("creates and edits unused department type %s including its code", async (code) => {
    let items: object[] = []
    const fetchMock = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "POST") {
        const created = { id: "new-type", is_active: true, ...JSON.parse(String(init.body)) }
        items = [created]
        return Response.json(created, { status: 201 })
      }
      if (init?.method === "PATCH") {
        items = [{ ...items[0], ...JSON.parse(String(init.body)) }]
        return Response.json(items[0])
      }
      return Response.json(items)
    })
    vi.stubGlobal("fetch", fetchMock)
    render(<OrganizationTypeMaintenance token="synthetic" canAdmin />)
    fireEvent.click(screen.getByRole("button", { name: "新增部门类型" }))
    fireEvent.change(screen.getByLabelText("编号"), { target: { value: code } })
    fireEvent.change(screen.getByLabelText("名称"), { target: { value: "验收类型" } })
    fireEvent.click(screen.getByRole("button", { name: "保 存" }))
    expect(await screen.findByText("验收类型", { selector: "td" })).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "编辑" }))
    expect(screen.getByLabelText("编号")).toBeEnabled()
    fireEvent.change(screen.getByLabelText("编号"), { target: { value: `${code}_EDIT` } })
    fireEvent.change(screen.getByLabelText("名称"), { target: { value: "新名称" } })
    expect(screen.queryByLabelText("修改原因")).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "保 存" }))
    expect(await screen.findByText("新名称", { selector: "td" })).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledWith("/api/v1/organization-types", expect.objectContaining({ method: "POST" }))
    const createCall = fetchMock.mock.calls.find(([, init]) => init?.method === "POST")
    expect(JSON.parse(String(createCall?.[1]?.body)).code).toBe(code)
    expect(fetchMock).toHaveBeenCalledWith("/api/v1/organization-types/new-type", expect.objectContaining({ method: "PATCH" }))
    const editCall = fetchMock.mock.calls.find(([, init]) => init?.method === "PATCH")
    expect(JSON.parse(String(editCall?.[1]?.body)).code).toBe(`${code}_EDIT`)
    expect(JSON.parse(String(editCall?.[1]?.body))).not.toHaveProperty("change_reason")
  })
  it("uses the organization type API and preserves a rejected disable operation", async () => {
    const item = { id: "synthetic-id", code: "BG", name: "事业群", sort_order: 0, is_active: true }
    const fetchMock = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) =>
      init?.method === "PATCH"
        ? Response.json({ code: "ORGANIZATION_TYPE_IN_USE", message: "部门类型仍被引用，不能停用" }, { status: 409 })
        : Response.json([item]))
    vi.stubGlobal("fetch", fetchMock)
    render(<OrganizationTypeMaintenance token="synthetic" canAdmin />)
    expect(await screen.findByText("事业群")).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "禁用" }))
    fireEvent.change(screen.getByLabelText("启停原因"), { target: { value: "合成验收" } })
    fireEvent.click(screen.getByRole("button", { name: "OK" }))
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/v1/organization-types/synthetic-id", expect.objectContaining({ method: "PATCH", body: JSON.stringify({ is_active: false, change_reason: "合成验收" }) })))
    expect((await screen.findAllByText("部门类型仍被引用，不能停用")).length).toBeGreaterThan(0)
    expect(screen.getByText("启用", { selector: ".ant-tag" })).toBeInTheDocument()
  })
  it("does not offer write actions to a viewer", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Response.json([])))
    render(<OrganizationTypeMaintenance token="synthetic" canAdmin={false} />)
    await waitFor(() => expect(fetch).toHaveBeenCalled())
    expect(screen.queryByRole("button", { name: "新增部门类型" })).not.toBeInTheDocument()
  })
})
