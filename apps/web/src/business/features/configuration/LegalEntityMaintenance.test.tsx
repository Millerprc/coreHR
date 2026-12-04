// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
// ORG-LEGAL-20261201: 法人集中维护的表单、分页与冲突回归。
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { LegalEntityMaintenance } from "./LegalEntityMaintenance"

const entity = { id: "entity-1", code: "ENTITY", name: "测试法人", registered_name: "测试注册名称", country_code: "CN", registration_number: "123", status: "active", effective_from: "2026-01-01", effective_to: null }

describe("LegalEntityMaintenance", () => {
  beforeEach(() => vi.restoreAllMocks())

  // ORG-LEGAL-STATUS-20261201: 日期有效性以服务端为准，不能因active误显示有效。
  it.each(["effective", "expired", "not_yet_effective", undefined])("renders independent server effective status %s", async (effectiveStatus) => {
    vi.stubGlobal("fetch", vi.fn(async () => Response.json({ items: [{ ...entity, effective_status: effectiveStatus, effective_to: "2000-01-01" }], total: 1 })))
    render(<LegalEntityMaintenance token="synthetic" />)
    expect(await screen.findByText("测试法人")).toBeInTheDocument()
    expect(screen.getByRole("columnheader", { name: "管理状态" })).toBeInTheDocument()
    expect(screen.getByRole("columnheader", { name: "有效状态" })).toBeInTheDocument()
    expect(screen.getByText(effectiveStatus === "effective" ? "有效" : effectiveStatus === "expired" ? "已失效" : effectiveStatus === "not_yet_effective" ? "未生效" : "待确认")).toBeInTheDocument()
  })

  it.each(["active", "inactive"])("confirms status change from %s, prevents duplicates and refreshes", async (status) => {
    let finish!: (response: Response) => void
    const request = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => init?.method === "POST"
      ? new Promise<Response>((resolve) => { finish = resolve })
      : Response.json({ items: [{ ...entity, status, effective_status: "expired" }], total: 1 }))
    vi.stubGlobal("fetch", request)
    render(<LegalEntityMaintenance token="synthetic" />)
    fireEvent.click(await screen.findByRole("button", { name: status === "active" ? /禁\s*用/ : /启\s*用/ }))
    expect(request.mock.calls.filter(([, init]) => init?.method === "POST")).toHaveLength(0)
    expect(screen.getByRole("button", { name: /编\s*辑/ })).toBeDisabled()
    if (status === "inactive") expect(screen.getByText(/启用不会改变有效日期/)).toBeInTheDocument()
    const confirm = screen.getByRole("button", { name: status === "active" ? "确认禁用" : "确认启用" })
    fireEvent.click(confirm)
    fireEvent.click(confirm)
    await waitFor(() => expect(request.mock.calls.filter(([, init]) => init?.method === "POST")).toHaveLength(1))
    expect(request).toHaveBeenCalledWith("/api/v1/workforce/legal-entities/entity-1/status", expect.objectContaining({ method: "POST", body: JSON.stringify({ status: status === "active" ? "inactive" : "active" }) }))
    expect(screen.getByRole("button", { name: "取消" })).toBeDisabled()
    await act(async () => finish(Response.json(entity)))
    await waitFor(() => expect(request.mock.calls.filter(([, init]) => init?.method === "GET")).toHaveLength(2))
    expect(screen.getByText("已失效")).toBeInTheDocument()
  })

  it("keeps a failed status confirmation open with a readable error", async () => {
    vi.stubGlobal("fetch", vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => init?.method === "POST"
      ? Response.json({ message: "没有操作权限" }, { status: 403 }) : Response.json({ items: [entity], total: 1 })))
    render(<LegalEntityMaintenance token="synthetic" />)
    fireEvent.click(await screen.findByRole("button", { name: /禁\s*用/ }))
    fireEvent.click(screen.getByRole("button", { name: "确认禁用" }))
    expect(await screen.findByText("没有操作权限")).toBeInTheDocument()
    await waitFor(() => expect(screen.getByRole("button", { name: /确认禁用/ })).toBeEnabled())
  })

  it.each([200, 409])("ignores old account status completion (%s)", async (status) => {
    let finish!: (response: Response) => void
    const request = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => init?.method === "POST"
      ? new Promise<Response>((resolve) => { finish = resolve }) : Response.json({ items: [entity], total: 1 }))
    vi.stubGlobal("fetch", request)
    const { rerender } = render(<LegalEntityMaintenance token="old" />)
    fireEvent.click(await screen.findByRole("button", { name: /禁\s*用/ }))
    fireEvent.click(screen.getByRole("button", { name: "确认禁用" }))
    await waitFor(() => expect(request.mock.calls.some(([, init]) => init?.method === "POST")).toBe(true))
    rerender(<LegalEntityMaintenance token="new" />)
    fireEvent.click(await screen.findByRole("button", { name: /编\s*辑/ }))
    await act(async () => finish(Response.json(status === 200 ? entity : { message: "旧账号错误" }, { status })))
    expect(screen.getByLabelText("法人名称")).toHaveValue(entity.name)
    expect(screen.queryByText("旧账号错误")).not.toBeInTheDocument()
    expect(request.mock.calls.filter(([, init]) => init?.method === "GET")).toHaveLength(2)
  })

  it("loads all fields and only patches changed fields, clearing optional values to null", async () => {
    const request = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => init?.method === "PATCH"
      ? Response.json(entity) : Response.json({ items: [entity], total: 1 }))
    vi.stubGlobal("fetch", request)
    render(<LegalEntityMaintenance token="synthetic" />)
    expect(await screen.findByText("测试注册名称")).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: /编\s*辑/ }))
    expect(screen.getByLabelText("注册号")).toHaveValue("123")
    expect(screen.getByLabelText("生效日期")).toHaveValue("2026-01-01")
    expect(screen.queryByLabelText("变更原因")).not.toBeInTheDocument()
    fireEvent.change(screen.getByLabelText("法人名称"), { target: { value: "新名称" } })
    fireEvent.change(screen.getByLabelText("注册名称"), { target: { value: "" } })
    fireEvent.click(screen.getByRole("button", { name: "保存" }))
    await waitFor(() => expect(request).toHaveBeenCalledWith("/api/v1/workforce/legal-entities/entity-1", expect.objectContaining({ method: "PATCH", body: JSON.stringify({ name: "新名称", registered_name: null }) })))
  })

  it("creates without a reason, prevents duplicate writes and protects pending input", async () => {
    let finish!: (response: Response) => void
    const request = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => init?.method === "POST"
      ? new Promise<Response>((resolve) => { finish = resolve }) : Response.json({ items: [], total: 0 }))
    vi.stubGlobal("fetch", request)
    render(<LegalEntityMaintenance token="synthetic" />)
    fireEvent.click(screen.getByRole("button", { name: "新建法人主体" }))
    fireEvent.change(screen.getByLabelText("法人编号"), { target: { value: "NEW" } })
    fireEvent.change(screen.getByLabelText("法人名称"), { target: { value: "新法人" } })
    fireEvent.click(screen.getByRole("button", { name: "保存" }))
    fireEvent.click(screen.getByRole("button", { name: "保存" }))
    await waitFor(() => expect(request.mock.calls.filter(([, init]) => init?.method === "POST")).toHaveLength(1))
    expect(screen.getByLabelText("法人名称")).toBeDisabled()
    expect(screen.getByRole("button", { name: "取消" })).toBeDisabled()
    const body = JSON.parse(String(request.mock.calls.find(([, init]) => init?.method === "POST")?.[1]?.body))
    expect(body).toMatchObject({ code: "NEW", name: "新法人", registered_name: null, registration_number: null, effective_to: null })
    expect(body).not.toHaveProperty("change_reason")
    await act(async () => finish(Response.json(entity)))
    await waitFor(() => expect(request.mock.calls.filter(([, init]) => init?.method === "GET")).toHaveLength(2))
    expect(screen.getByRole("button", { name: "新建法人主体" })).not.toBeDisabled()
  })

  it("keeps edits when the server rejects referenced or historical records", async () => {
    const request = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => init?.method === "PATCH"
      ? Response.json({ message: "法人主体已被引用，不能修改编号" }, { status: 409 })
      : Response.json({ items: [{ ...entity, effective_to: "2026-02-01" }], total: 1 }))
    vi.stubGlobal("fetch", request)
    render(<LegalEntityMaintenance token="synthetic" />)
    fireEvent.click(await screen.findByRole("button", { name: /编\s*辑/ }))
    fireEvent.change(screen.getByLabelText("法人编号"), { target: { value: "CHANGED" } })
    fireEvent.click(screen.getByRole("button", { name: "保存" }))
    expect(await screen.findByText(/保存失败：法人主体已被引用/)).toBeInTheDocument()
    expect(screen.getByLabelText("法人编号")).toHaveValue("CHANGED")
  })

  it("paginates on the server and ignores an older late response", async () => {
    let finishOld!: (response: Response) => void
    const request = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
      if (new Headers(init?.headers).get("Authorization") === "Bearer old") return new Promise<Response>((resolve) => { finishOld = resolve })
      return Response.json({ items: [entity], total: 21 })
    })
    vi.stubGlobal("fetch", request)
    const { rerender } = render(<LegalEntityMaintenance token="old" />)
    rerender(<LegalEntityMaintenance token="new" />)
    expect(await screen.findByText("测试法人")).toBeInTheDocument()
    await act(async () => finishOld(Response.json({ items: [{ ...entity, name: "迟到数据" }], total: 1 })))
    expect(screen.queryByText("迟到数据")).not.toBeInTheDocument()
    fireEvent.click(screen.getByTitle("2"))
    await waitFor(() => expect(request).toHaveBeenCalledWith("/api/v1/workforce/legal-entities?limit=20&offset=20", expect.anything()))
  })

  it.each([200, 409])("ignores an old account's pending save completion (%s)", async (status) => {
    let finish!: (response: Response) => void
    const request = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "PATCH") return new Promise<Response>((resolve) => { finish = resolve })
      const current = new Headers(init?.headers).get("Authorization") === "Bearer new"
      return Response.json({ items: [{ ...entity, name: current ? "新账号法人" : "原账号法人" }], total: 1 })
    })
    vi.stubGlobal("fetch", request)
    const { rerender } = render(<LegalEntityMaintenance token="old" />)
    fireEvent.click(await screen.findByRole("button", { name: /编\s*辑/ }))
    fireEvent.change(screen.getByLabelText("法人名称"), { target: { value: "保存中" } })
    fireEvent.click(screen.getByRole("button", { name: "保存" }))
    await waitFor(() => expect(request.mock.calls.some(([, init]) => init?.method === "PATCH")).toBe(true))
    rerender(<LegalEntityMaintenance token="new" />)
    expect(await screen.findByText("新账号法人")).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: /编\s*辑/ }))
    fireEvent.change(screen.getByLabelText("法人名称"), { target: { value: "新账号编辑中" } })
    await act(async () => finish(Response.json(status === 200 ? entity : { message: "旧账号保存失败" }, { status })))
    expect(screen.getByLabelText("法人名称")).toHaveValue("新账号编辑中")
    expect(screen.getByLabelText("法人名称")).not.toBeDisabled()
    expect(screen.queryByText(/旧账号保存失败/)).not.toBeInTheDocument()
    expect(request.mock.calls.filter(([, init]) => init?.method === "GET")).toHaveLength(2)
  })
})
