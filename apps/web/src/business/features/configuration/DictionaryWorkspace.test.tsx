// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { DictionaryWorkspace, GeneralDictionaryWorkspace } from "./DictionaryWorkspace"


const dictionary = {
  id: "20000000-0000-0000-0000-000000000001",
  code: "CUSTOM_TYPE",
  name: "人员类型",
  english_name: null,
  description: null,
  source: "manual",
  is_active: true,
}


describe("DictionaryWorkspace", () => {
  it("PEOPLE-DICT-MOVE-20261201 excludes personnel dictionaries before selecting or loading items", async () => {
    const request = vi.fn(async (input: RequestInfo | URL) => String(input).endsWith("/items")
      ? Response.json({ items: [], total: 0 })
      : Response.json({ items: [
        { ...dictionary, id: "employee", code: "EMPLOYEE_TYPE", name: "员工类型" },
        { ...dictionary, id: "labels", code: "PERSON_LABEL_LIBRARY", name: "员工标签库" },
        dictionary,
      ], total: 3 }))
    vi.stubGlobal("fetch", request)
    render(<GeneralDictionaryWorkspace token="synthetic" canAdmin />)
    await screen.findByRole("button", { name: "编辑字典" })
    expect(screen.queryByText("员工类型")).not.toBeInTheDocument()
    expect(screen.queryByText("员工标签库")).not.toBeInTheDocument()
    await waitFor(() => expect(request).toHaveBeenCalledWith(`/api/v1/configuration/dictionaries/${dictionary.id}/items`, expect.anything()))
    expect(request.mock.calls.some(([url]) => /\/(employee|labels)\/items/.test(String(url)))).toBe(false)
  })

  it("ORG-LEGAL-20261201 only mounts legal entities for workforce administrators", async () => {
    const request = vi.fn(async (input: RequestInfo | URL) => Response.json(String(input).includes("/organization-types") ? [] : { items: [], total: 0 }))
    vi.stubGlobal("fetch", request)
    const { rerender } = render(<DictionaryWorkspace token="synthetic" />)
    expect(screen.queryByRole("tab", { name: "法人主体" })).not.toBeInTheDocument()
    expect(request).not.toHaveBeenCalled()
    rerender(<DictionaryWorkspace token="synthetic" canAdminWorkforce canViewOrganization />)
    expect(screen.getAllByRole("tab").map((tab) => tab.textContent)).toEqual(["组织管理基础资料", "法人主体", "职位基础资料"])
    expect(screen.queryByRole("tab", { name: "通用字典" })).not.toBeInTheDocument()
    expect(screen.getByRole("tab", { name: "组织管理基础资料" })).toHaveAttribute("aria-selected", "true")
    expect(request.mock.calls.some((call) => String(call[0]).includes("legal-entities"))).toBe(false)
    fireEvent.click(screen.getByRole("tab", { name: "法人主体" }))
    await waitFor(() => expect(request).toHaveBeenCalledWith("/api/v1/workforce/legal-entities?limit=20&offset=0", expect.anything()))
    expect(request.mock.calls.some(([url]) => String(url).includes("/configuration/dictionaries"))).toBe(false)
  })
  it("edits a dictionary definition including an unused code without a reason", async () => {
    let current = { ...dictionary, code: "CUSTOM" }
    const request = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "PATCH") {
        current = { ...current, ...JSON.parse(String(init.body)) }
        return Response.json(current)
      }
      return String(input).includes("/items") ? Response.json({ items: [], total: 0 }) : Response.json({ items: [current], total: 1 })
    })
    vi.stubGlobal("fetch", request)
    render(<GeneralDictionaryWorkspace token="synthetic" canAdmin />)
    fireEvent.click(await screen.findByRole("button", { name: "编辑字典" }))
    fireEvent.change(screen.getByLabelText("代码"), { target: { value: "CORRECTED" } })
    fireEvent.change(screen.getByLabelText("中文名称"), { target: { value: "已修改字典" } })
    fireEvent.click(screen.getByRole("button", { name: "保存" }))
    await waitFor(() => expect(request).toHaveBeenCalledWith(`/api/v1/configuration/dictionaries/${dictionary.id}`, expect.objectContaining({ method: "PATCH", body: expect.stringContaining("CORRECTED") })))
    expect((await screen.findAllByText("已修改字典")).length).toBeGreaterThan(0)
  })
  beforeEach(() => vi.restoreAllMocks())

  it("loads a dictionary tree and creates a synthetic dictionary item", async () => {
    let items = [
      {
        id: "21000000-0000-0000-0000-000000000001",
        dictionary_id: dictionary.id,
        parent_item_id: null,
        code: "REGULAR",
        name: "正式员工",
        english_name: null,
        sort_order: 0,
        level: 0,
        description: null,
        is_active: true,
      },
    ]
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = String(input)
      if (path.endsWith("/configuration/dictionaries?limit=200&offset=0")) {
        return Response.json({ items: [dictionary], total: 1, limit: 200, offset: 0 })
      }
      if (path.endsWith(`/configuration/dictionaries/${dictionary.id}/items`) && init?.method === "POST") {
        const body = JSON.parse(String(init.body)) as { code: string; name: string }
        const created = {
          ...items[0],
          id: "21000000-0000-0000-0000-000000000002",
          code: body.code,
          name: body.name,
          sort_order: 1,
        }
        items = [...items, created]
        return Response.json(created, { status: 201 })
      }
      if (path.endsWith(`/configuration/dictionaries/${dictionary.id}/items`)) {
        return Response.json({ items, total: items.length })
      }
      return Response.json({}, { status: 404 })
    })
    vi.stubGlobal("fetch", fetchMock)

    render(<GeneralDictionaryWorkspace token="synthetic-token" canAdmin />)

    expect(await screen.findByText("正式员工")).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "新建字典项" }))
    fireEvent.change(screen.getByLabelText("代码"), { target: { value: "CAMPUS" } })
    fireEvent.change(screen.getByLabelText("中文名称"), { target: { value: "校招生" } })
    fireEvent.click(screen.getByRole("button", { name: "保存" }))

    expect(await screen.findByText("校招生")).toBeInTheDocument()
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        `/api/v1/configuration/dictionaries/${dictionary.id}/items`,
        expect.objectContaining({ method: "POST" }),
      )
    })
  })

  it("shows a permission-specific state for a denied viewer", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => Response.json(
        { code: "PERMISSION_DENIED", message: "没有配置查看权限" },
        { status: 403 },
      )),
    )

    render(<GeneralDictionaryWorkspace token="restricted-token" canAdmin={false} />)

    expect(await screen.findByText("无权查看基础资料")).toBeInTheDocument()
  })
})
