// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"

import { LeavePanel } from "./LeavePanel"
import { LeaveGrantPanel } from "./LeaveGrantPanel"
import { RuleShiftPanel } from "./RuleShiftPanel"
import { ScheduleManagementPanel } from "./ScheduleManagementPanel"

const page = (items: unknown[]) => ({ items, total: items.length, limit: 200, offset: 0 })

function stubPages(pages: Record<string, unknown[]>, patchResponse?: () => Promise<Response>) {
  const patches: { path: string; body: Record<string, unknown> }[] = []
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = String(input)
    if (init?.method === "PATCH") {
      const body = JSON.parse(String(init.body)) as Record<string, unknown>
      patches.push({ path, body })
      if (patchResponse) return patchResponse()
      return Response.json(body)
    }
    const resource = Object.keys(pages).find((key) => path.includes(`/${key}?`))
    return Response.json(page(resource ? pages[resource] : []))
  }))
  return patches
}

describe("attendance master direct editing", () => {
  afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks() })

  it.each([
    { Component: LeavePanel, resource: "leave-types", title: "编辑假期类型", label: "类型名称", save: "保 存", row: { id: "leave", code: "LEAVE", name: "测试资料", unit: "day", status: "active", rules: {} } },
    { Component: RuleShiftPanel, resource: "rule-sets", title: "编辑考勤规则草稿", label: "规则名称", save: "保存草稿", row: { id: "rule", code: "RULE", name: "测试资料", timezone: "Asia/Shanghai", effective_from: "2026-01-01", effective_to: null, version: 1, status: "draft", rules: {} } },
    { Component: LeaveGrantPanel, resource: "leave-grant-rules", title: "编辑发假额度规则草稿", label: "名称", save: "保存草稿", row: { id: "grant", code: "GRANT", name: "测试资料", leave_type_id: "leave", effective_from: "2026-01-01", status: "draft", version: 1, rules: {} } },
    { Component: ScheduleManagementPanel, resource: "flexible-windows", title: "编辑弹性窗口草稿", label: "窗口名称", save: "保 存", row: { id: "window", code: "WINDOW", name: "测试资料", schedule_type_id: "type", standard_daily_minutes: 480, status: "draft", rules: {} } },
  ])("$title retains input on 409 and cannot close during saving", async ({ Component, resource, title, label, save, row }) => {
    let finish!: (response: Response) => void
    const pending = new Promise<Response>((resolve) => { finish = resolve })
    const patches = stubPages({ [resource]: [row] }, () => pending)
    render(<Component token="synthetic" canAdmin />)
    fireEvent.click(await screen.findByRole("button", { name: "编辑" }))
    const dialog = await screen.findByRole("dialog", { name: title })
    fireEvent.change(within(dialog).getByLabelText(label), { target: { value: "保留我的修改" } })
    fireEvent.click(within(dialog).getByRole("button", { name: save }))
    await waitFor(() => expect(patches).toHaveLength(1))
    expect(within(dialog).getByRole("button", { name: /取\s*消|Cancel/ })).toBeDisabled()
    fireEvent.keyDown(dialog, { key: "Escape", keyCode: 27 })
    // jsdom does not finish Ant Design's CSS entrance animation; assert the open dialog remains mounted.
    expect(dialog).toBeInTheDocument()
    finish(Response.json({ code: "IN_USE", message: "已引用，不能修改结构" }, { status: 409 }))
    expect(await within(dialog).findByText("已引用，不能修改结构")).toBeInTheDocument()
    expect(within(dialog).getByLabelText(label)).toHaveValue("保留我的修改")
    expect(within(dialog).getByRole("button", { name: /取\s*消|Cancel/ })).toBeEnabled()
  })

  it("preserves non-visible leave rules and unchanged missing balance mode during a name correction", async () => {
    const patches = stubPages({ "leave-types": [{ id: "leave-1", code: "Leave01", name: "合成假期", unit: "day", status: "active", rules: { custom: true } }] })
    render(<LeavePanel token="synthetic" canAdmin />)
    fireEvent.click(await screen.findByRole("button", { name: "编辑" }))
    const dialog = await screen.findByRole("dialog", { name: "编辑假期类型" })
    fireEvent.change(within(dialog).getByLabelText("类型名称"), { target: { value: "更正名称" } })
    fireEvent.click(within(dialog).getByRole("button", { name: "保 存" }))
    await waitFor(() => expect(patches).toHaveLength(1))
    expect(patches[0]).toEqual({ path: expect.stringContaining("/leave-types/leave-1"), body: { code: "Leave01", name: "更正名称", unit: "day", rules: { custom: true } } })
  })

  it("exposes editing only for draft attendance rules and saves a renamed code", async () => {
    const base = { timezone: "Asia/Shanghai", effective_from: "2026-01-01", effective_to: "2026-12-31", version: 1, rules: {} }
    const patches = stubPages({ "rule-sets": [
      { ...base, id: "draft", code: "DRAFT", name: "草稿规则", status: "draft" },
      { ...base, id: "active", code: "ACTIVE", name: "发布规则", status: "active" },
    ] })
    render(<RuleShiftPanel token="synthetic" canAdmin />)
    fireEvent.click(await screen.findByRole("button", { name: "编辑" }))
    const dialog = await screen.findByRole("dialog", { name: "编辑考勤规则草稿" })
    fireEvent.change(within(dialog).getByLabelText("规则代码"), { target: { value: "RENAMED" } })
    fireEvent.click(within(dialog).getByRole("button", { name: "保存草稿" }))
    await waitFor(() => expect(patches).toHaveLength(1))
    expect(patches[0].body).toMatchObject({ code: "RENAMED", effective_to: "2026-12-31" })
  })

  it("edits a leave grant draft without changing blank policy fields to invented defaults", async () => {
    const patches = stubPages({ "leave-types": [{ id: "leave-1", name: "合成假期" }], "leave-grant-rules": [{
      id: "grant-1", code: "GRANT", name: "合成发假规则", status: "draft", version: 1, leave_type_id: "leave-1",
      effective_from: "2026-01-01", effective_to: null, entitlement_days: null, seniority_min_years: null,
      seniority_max_years: null, proration_method: null, accrual_frequency: null, cap_days: null,
      carryover_cap_days: null, valid_from: null, valid_to: null, reset_policy: null, termination_policy: null, rules: {},
    }] })
    render(<LeaveGrantPanel token="synthetic" canAdmin />)
    fireEvent.click(await screen.findByRole("button", { name: "编辑" }))
    const dialog = await screen.findByRole("dialog", { name: "编辑发假额度规则草稿" })
    fireEvent.change(within(dialog).getByLabelText("名称"), { target: { value: "更正发假名称" } })
    fireEvent.click(within(dialog).getByRole("button", { name: "保存草稿" }))
    await waitFor(() => expect(patches).toHaveLength(1))
    expect(patches[0].body).toMatchObject({ name: "更正发假名称", entitlement_days: null, effective_to: null })
  })
})
