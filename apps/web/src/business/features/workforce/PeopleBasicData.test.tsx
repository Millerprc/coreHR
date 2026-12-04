// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
// UI-BUTTON-20261201: 员工类型工具栏主按钮靠右，禁用行操作显示危险样式。
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { beforeEach, expect, it, vi } from "vitest"
import { PeopleBasicData } from "./PeopleBasicData"

const item = { id: "type-1", code: "REGULAR", name: "正式员工", sort_order: 0, description: null, is_active: true }
beforeEach(() => { vi.restoreAllMocks(); vi.stubGlobal("fetch", vi.fn()) })

it("PEOPLE-DICT-MOVE-20261201 loads and edits the shared label library only after selecting its tab", async () => {
  const base = "/api/v1/workforce/label-library-maintenance"
  const dictionary = { id: "labels", code: "PERSON_LABEL_LIBRARY", name: "员工标签库", is_active: true }
  let label = { id: "label-item", dictionary_id: "labels", code: "SKILL", name: "技能类型", parent_item_id: null, level: 0, sort_order: 0, is_active: true }
  const request = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = String(input)
    if (path === "/api/v1/workforce/employee-types") return Response.json({ items: [item], total: 1 })
    if (path === `${base}/dictionary-items/label-item` && init?.method === "PATCH") {
      label = { ...label, ...JSON.parse(String(init.body)) }
      return Response.json(label)
    }
    if (path === `${base}/dictionaries/labels/items`) return Response.json({ items: [label], total: 1 })
    if (path === `${base}/dictionaries?limit=200&offset=0`) return Response.json({ items: [dictionary], total: 1 })
    return Response.json({ message: "unexpected request" }, { status: 404 })
  })
  vi.stubGlobal("fetch", request)
  render(<PeopleBasicData token="token" />)
  await screen.findByRole("cell", { name: "正式员工" })
  expect(request).toHaveBeenCalledTimes(1)
  fireEvent.click(screen.getByRole("tab", { name: "员工标签库" }))
  fireEvent.click(await screen.findByText("技能类型"))
  expect(screen.queryByRole("button", { name: "新建字典" })).not.toBeInTheDocument()
  expect(screen.queryByRole("button", { name: "编辑字典" })).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole("button", { name: /编\s*辑/ }))
  fireEvent.change(screen.getByLabelText("中文名称"), { target: { value: "技能分组" } })
  fireEvent.click(screen.getByRole("button", { name: "保存" }))
  expect(await screen.findByText("技能分组")).toBeInTheDocument()
  expect(request).toHaveBeenCalledWith(`${base}/dictionary-items/label-item`, expect.objectContaining({ method: "PATCH", body: expect.stringContaining("技能分组") }))
  expect(request.mock.calls.some(([url]) => String(url).startsWith("/api/v1/configuration"))).toBe(false)
})

it("initializes a missing label library using its fixed shared code without writing on GET", async () => {
  vi.mocked(fetch).mockImplementation(async () => Response.json({ items: [], total: 0 }))
  render(<PeopleBasicData token="token" />)
  fireEvent.click(screen.getByRole("tab", { name: "员工标签库" }))
  fireEvent.click(await screen.findByRole("button", { name: "初始化员工标签库" }))
  expect(screen.getByLabelText("代码")).toHaveValue("PERSON_LABEL_LIBRARY")
  expect(screen.getByLabelText("代码")).toBeDisabled()
  expect(vi.mocked(fetch).mock.calls.every(([, init]) => !init?.method || init.method === "GET")).toBe(true)
})

it("uses secondary-first toolbar and compact danger row actions", async () => {
  vi.mocked(fetch).mockResolvedValueOnce(Response.json({ items: [item], total: 1 }))
  render(<PeopleBasicData token="token" />)
  const disable = await screen.findByRole("button", { name: "禁用" })
  expect(disable).toHaveClass("ant-btn-link", "ant-btn-sm", "ant-btn-dangerous")
  expect(screen.getByRole("button", { name: "编辑" })).toHaveClass("ant-btn-link", "ant-btn-sm")
  const toolbar = screen.getByRole("button", { name: "新增员工类型" }).closest(".tab-actions")
  expect(Array.from(toolbar!.querySelectorAll("button"), button => button.textContent?.replace(/\s/g, "")))
    .toEqual(["刷新", "新增员工类型"])
  expect(toolbar).toHaveStyle({ flexWrap: "wrap" })
})

it.each(["success", "failure", "before-refresh"])("ignores stale initial GET after saving (%s)", async (order) => {
  let finishInitial!: (response: Response) => void
  let finishRefresh!: (response: Response) => void
  vi.mocked(fetch).mockImplementationOnce(() => new Promise((resolve) => { finishInitial = resolve }))
    .mockResolvedValueOnce(Response.json(item))
    .mockImplementationOnce(() => new Promise((resolve) => { finishRefresh = resolve }))
  render(<PeopleBasicData token="token" />)
  fireEvent.click(screen.getByRole("button", { name: "新增员工类型" }))
  fireEvent.change(screen.getByLabelText("编号"), { target: { value: "REGULAR" } })
  fireEvent.change(screen.getByLabelText("名称"), { target: { value: "正式员工" } })
  fireEvent.click(screen.getByRole("button", { name: /保\s*存/ }))
  await waitFor(() => expect(fetch).toHaveBeenCalledTimes(3))
  if (order === "before-refresh") {
    await act(async () => { finishInitial(Response.json({ items: [], total: 0 })) })
    expect(document.querySelector('.ant-table-wrapper [aria-busy="true"]')).not.toBeNull()
  }
  await act(async () => { finishRefresh(Response.json({ items: [item], total: 1 })) })
  expect(await screen.findByRole("cell", { name: "正式员工" })).toBeInTheDocument()
  if (order !== "before-refresh") {
    await act(async () => {
      finishInitial(order === "failure" ? Response.json({ message: "旧请求错误" }, { status: 500 }) : Response.json({ items: [], total: 0 }))
    })
  }
  expect(screen.getByRole("cell", { name: "正式员工" })).toBeInTheDocument()
  expect(screen.queryByText("旧请求错误")).not.toBeInTheDocument()
  expect(document.querySelector('.ant-table-wrapper [aria-busy="true"]')).toBeNull()
})

it("creates a type without a technical dictionary or reason form", async () => {
  vi.mocked(fetch).mockResolvedValueOnce(Response.json({ items: [], total: 0 }))
    .mockResolvedValueOnce(Response.json(item)).mockResolvedValueOnce(Response.json({ items: [item], total: 1 }))
  render(<PeopleBasicData token="token" />)
  await waitFor(() => expect(fetch).toHaveBeenCalledTimes(1))
  fireEvent.click(screen.getByRole("button", { name: "新增员工类型" }))
  expect(screen.getByLabelText("编号")).toHaveAttribute("maxlength", "50")
  fireEvent.change(screen.getByLabelText("编号"), { target: { value: "REGULAR" } })
  fireEvent.change(screen.getByLabelText("名称"), { target: { value: "正式员工" } })
  expect(screen.queryByLabelText("原因")).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole("button", { name: /保\s*存/ }))
  expect(await screen.findByRole("cell", { name: "正式员工" })).toBeInTheDocument()
  const call = vi.mocked(fetch).mock.calls.find(([, init]) => init?.method === "POST")
  expect(call?.[0]).toBe("/api/v1/workforce/employee-types")
  expect(JSON.parse(String(call?.[1]?.body))).toEqual({ code: "REGULAR", name: "正式员工", sort_order: 0, description: null })
})

it("edits without reason and retains values after a failed save", async () => {
  vi.mocked(fetch).mockResolvedValueOnce(Response.json({ items: [item], total: 1 }))
    .mockResolvedValueOnce(Response.json({ message: "编号已引用，不能修改" }, { status: 409 }))
  render(<PeopleBasicData token="token" />)
  fireEvent.click(await screen.findByRole("button", { name: "编辑" }))
  expect(screen.getByLabelText("名称")).toHaveValue("正式员工")
  fireEvent.change(screen.getByLabelText("编号"), { target: { value: "NEW" } })
  fireEvent.click(screen.getByRole("button", { name: /保\s*存/ }))
  expect(await screen.findByText("编号已引用，不能修改")).toBeInTheDocument()
  expect(screen.getByLabelText("编号")).toHaveValue("NEW")
  expect(screen.getByRole("dialog")).toBeInTheDocument()
})

it("displays reference errors and supports enabling disabled items", async () => {
  vi.mocked(fetch).mockResolvedValueOnce(Response.json({ items: [item], total: 1 }))
    .mockResolvedValueOnce(Response.json({ message: "员工类型已被使用，不能停用" }, { status: 409 }))
  const view = render(<PeopleBasicData token="token" />)
  fireEvent.click(await screen.findByRole("button", { name: "禁用" }))
  expect(await screen.findByText("员工类型已被使用，不能停用")).toBeInTheDocument()
  expect(JSON.parse(String(vi.mocked(fetch).mock.calls[1][1]?.body))).toEqual({ is_active: false })
  view.unmount()
  vi.mocked(fetch).mockReset().mockResolvedValueOnce(Response.json({ items: [{ ...item, is_active: false }], total: 1 }))
    .mockResolvedValueOnce(Response.json(item)).mockResolvedValueOnce(Response.json({ items: [item], total: 1 }))
  render(<PeopleBasicData token="token" />)
  const enable = await screen.findByRole("button", { name: "启用" })
  expect(enable).not.toHaveClass("ant-btn-dangerous")
  fireEvent.click(enable)
  expect(await screen.findByRole("button", { name: "禁用" })).toBeInTheDocument()
  expect(JSON.parse(String(vi.mocked(fetch).mock.calls[1][1]?.body))).toEqual({ is_active: true })
})
