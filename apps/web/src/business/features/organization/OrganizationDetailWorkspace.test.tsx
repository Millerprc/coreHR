// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// UI-BUTTON-20261201: 撤销确认显示危险主按钮，取消编辑排在提交之前。
import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { OrganizationDetailWorkspace } from "./OrganizationDetailWorkspace"


const organizationId = "30000000-0000-0000-0000-000000000002"
const legalEntityId = "40000000-0000-0000-0000-000000000001"


describe("OrganizationDetailWorkspace", () => {
  beforeEach(() => {
    vi.restoreAllMocks()
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const path = String(input)
      if (path.includes(`/organizations/${organizationId}/events?`)) {
        return Response.json({ items: [
          {
            id: "32000000-0000-0000-0000-000000000001",
            organization_id: organizationId,
            event_type: "VERSION_CHANGE",
            effective_date: "2026-04-01",
            status: "applied",
            payload: {},
            expected_version: 2,
            idempotency_key: "33000000-0000-0000-0000-000000000001",
            change_reason: path.endsWith("offset=50") ? "第二页历史记录" : "设立能效BG",
            applied_at: "2026-04-01T00:00:00+08:00",
            cancelled_at: null,
          },
        ], total: 51, limit: 50, offset: Number(new URL(path, "http://localhost").searchParams.get("offset")) })
      }
      if (path.includes(`/organizations/${organizationId}/relations`)) {
        return Response.json({
          effective_at: "2026-08-20",
          legal_entity_ids: [legalEntityId],
          legal_entity_version: 1,
          leader_person_ids: [],
          hrg_person_ids: ["person-hrg"],
          leader_version: 1,
          bp_membership_ids: [],
        })
      }
      if (path.includes(`/organizations/${organizationId}?effective_at=`)) {
        return Response.json({
          id: organizationId,
          code: "NO.531475",
          name: "能效BG",
          organization_type_id: "31000000-0000-0000-0000-000000000002",
          organization_type_code: "BG",
          organization_type_name: "BG",
          parent_organization_id: "30000000-0000-0000-0000-000000000001",
          parent_organization_code: "NO.531400",
          country_code: "CN",
          status: "active",
          effective_from: "2026-04-01",
          effective_to: null,
          version: 2,
          aggregate_version: 5,
          edit_token: "synthetic-snapshot",
          planned_events: [],
        })
      }
      if (path.includes("/organizations/tree")) {
        return Response.json([
          {
            id: "30000000-0000-0000-0000-000000000001",
            code: "NO.531400",
            name: "能效集团",
            organization_type_code: "GROUP",
            status: "active",
            children: [{
              id: organizationId,
              code: "NO.531475",
              name: "能效BG",
              organization_type_code: "BG",
              status: "active",
              children: [],
            }],
          },
        ])
      }
      if (path.endsWith("/organization-types")) {
        return Response.json([
          { id: "31000000-0000-0000-0000-000000000002", code: "BG", name: "BG", sort_order: 2, is_active: true },
        ])
      }
      if (path.includes("/workforce/legal-entities")) {
        return Response.json({
          items: [{ id: legalEntityId, code: "LE001", name: "能效电子科技有限公司" }],
          total: 1,
        })
      }
      if (path.includes("/workforce/persons")) return Response.json({ items: [{ id: "person-hrg", display_name: "合成HRG", employee_number: "000001" }], total: 1 })
      return Response.json({}, { status: 404 })
    }))
  })

  it("edits current fields in place and keeps values after a failed atomic save", async () => {
    const originalFetch = vi.mocked(fetch).getMockImplementation()!
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (String(input).endsWith("/corrections")) return Response.json({ message: "版本冲突" }, { status: 409 })
      return originalFetch(input, init)
    }))
    render(<OrganizationDetailWorkspace token="synthetic-token" canAdmin organizationId={organizationId} initialEffectiveAt={null} />)
    fireEvent.click(await screen.findByRole("button", { name: /编\s*辑/ }))
    expect(await screen.findByRole("form", { name: "组织原位表单" })).toBeInTheDocument()
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument()
    expect(screen.getByLabelText("生效日期")).toBeDisabled()
    fireEvent.change(screen.getByLabelText("部门名称"), { target: { value: "更正名称" } })
    expect(screen.queryByLabelText("修改原因")).not.toBeInTheDocument()
    expect(screen.queryByLabelText("变更原因")).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "保 存" }))
    await waitFor(() => expect(vi.mocked(fetch).mock.calls.some(([path]) => String(path).endsWith("/corrections"))).toBe(true))
    expect(screen.getByLabelText("部门名称")).toHaveValue("更正名称")
    const call = vi.mocked(fetch).mock.calls.find(([path]) => String(path).endsWith("/corrections"))!
    expect(JSON.parse(String(call[1]?.body)).command).not.toHaveProperty("change_reason")
    expect(JSON.parse(String(call[1]?.body))).toMatchObject({
      name: "更正名称", legal_entity_ids: [legalEntityId], leader_person_ids: [], hrg_person_ids: ["person-hrg"],
      edit_token: "synthetic-snapshot", target_version: 2, command: { expected_version: 5 },
    })
    fireEvent.click(screen.getByRole("button", { name: "取消编辑" }))
    expect(await screen.findByRole("heading", { name: "能效BG" })).toBeInTheDocument()
    expect(screen.queryByRole("form")).not.toBeInTheDocument()
  })

  it("requires a user reason when scheduling a change", async () => {
    render(<OrganizationDetailWorkspace token="synthetic-token" canAdmin organizationId={organizationId} initialEffectiveAt={null} />)
    fireEvent.click(await screen.findByRole("button", { name: "添加变更" }))
    await screen.findByLabelText("变更原因")
    fireEvent.change(screen.getByLabelText("生效日期"), { target: { value: "2099-01-01" } })
    fireEvent.click(screen.getByRole("button", { name: "保 存" }))
    await waitFor(() => expect(screen.getByLabelText("变更原因")).toHaveAttribute("aria-invalid", "true"))
    expect(vi.mocked(fetch).mock.calls.some(([path, init]) => String(path).endsWith("/versions") && init?.method === "POST")).toBe(false)
    fireEvent.change(screen.getByLabelText("变更原因"), { target: { value: "调整组织职责" } })
    fireEvent.click(screen.getByRole("button", { name: "保 存" }))
    await waitFor(() => expect(vi.mocked(fetch).mock.calls.some(([path, init]) => String(path).endsWith("/versions") && init?.method === "POST")).toBe(true))
    const call = vi.mocked(fetch).mock.calls.find(([path, init]) => String(path).endsWith("/versions") && init?.method === "POST")!
    expect(JSON.parse(String(call[1]?.body)).command.change_reason).toBe("调整组织职责")
    expect(JSON.parse(String(call[1]?.body))).not.toHaveProperty("hrg_person_ids")
    expect(JSON.parse(String(call[1]?.body))).not.toHaveProperty("leader_person_ids")
  })

  it("does not offer editing for a historical timepoint", async () => {
    render(<OrganizationDetailWorkspace token="synthetic-token" canAdmin organizationId={organizationId} initialEffectiveAt="2020-01-01" />)
    await screen.findByRole("heading", { name: "能效BG" })
    expect(screen.queryByRole("button", { name: /编\s*辑/ })).not.toBeInTheDocument()
  })

  it("edits a future event in place and requires a reason to revoke it", async () => {
    const originalFetch = vi.mocked(fetch).getMockImplementation()!
    const event = {
      id: "future-event", organization_id: organizationId, event_type: "VERSION_CHANGE",
      effective_date: "2099-01-01", status: "planned", expected_version: 4,
      payload: { name: "待生效名称", organization_type_id: "31000000-0000-0000-0000-000000000002",
        parent_organization_id: null, country_code: "CN", status: "active",
        legal_entity_ids: [], leader_person_ids: [], hrg_person_ids: [] },
    }
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = String(input)
      if (path.includes("/events?")) return Response.json({ items: [event], total: 1 })
      if (path.includes(`/organizations/${organizationId}?effective_at=`)) {
        const response = await originalFetch(input, init)
        return Response.json({ ...await response.json(), planned_events: [event] })
      }
      if (path.includes("/organizations/tree?as_of=2099")) return Response.json({ message: "不支持未来组织树" }, { status: 422 })
      if (path.endsWith("/organization-events/future-event")) return Response.json(event)
      if (path.endsWith("/future-event/cancel")) return Response.json({ ...event, status: "cancelled" })
      return originalFetch(input, init)
    }))
    render(<OrganizationDetailWorkspace token="synthetic-token" canAdmin organizationId={organizationId} initialEffectiveAt="2099-01-01" />)
    fireEvent.click(await screen.findByRole("tab", { name: "变更记录" }))
    fireEvent.click(await screen.findByRole("button", { name: /编\s*辑/ }))
    expect(await screen.findByLabelText("部门名称")).toHaveValue("待生效名称")
    expect(screen.getByLabelText("生效日期")).toBeDisabled()
    fireEvent.change(screen.getByLabelText("部门名称"), { target: { value: "修正未来名称" } })
    expect(screen.queryByLabelText("变更原因")).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "保 存" }))
    await waitFor(() => expect(vi.mocked(fetch).mock.calls.some(([path, init]) => String(path).endsWith("/future-event") && init?.method === "PATCH")).toBe(true))
    const edited = vi.mocked(fetch).mock.calls.find(([path, init]) => String(path).endsWith("/future-event") && init?.method === "PATCH")!
    expect(JSON.parse(String(edited[1]?.body)).command).not.toHaveProperty("change_reason")
    await screen.findByRole("tab", { name: "变更记录" })
    fireEvent.click(screen.getByRole("tab", { name: "变更记录" }))
    fireEvent.click(await screen.findByRole("button", { name: /撤\s*销/ }))
    const confirmCancel = await screen.findByRole("button", { name: "确认撤销" })
    expect(confirmCancel).toHaveClass("ant-btn-primary", "ant-btn-dangerous")
    const cancelEdit = screen.getByRole("button", { name: "取消编辑" })
    expect(cancelEdit).not.toHaveClass("ant-btn-dangerous")
    expect(cancelEdit.compareDocumentPosition(confirmCancel) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    fireEvent.click(confirmCancel)
    expect(vi.mocked(fetch).mock.calls.some(([path]) => String(path).endsWith("/cancel"))).toBe(false)
    fireEvent.change(screen.getByLabelText("撤销原因"), { target: { value: "计划撤回" } })
    fireEvent.click(screen.getByRole("button", { name: "确认撤销" }))
    await waitFor(() => expect(vi.mocked(fetch).mock.calls.some(([path]) => String(path).endsWith("/cancel"))).toBe(true))
    const cancel = vi.mocked(fetch).mock.calls.find(([path]) => String(path).endsWith("/cancel"))!
    expect(JSON.parse(String(cancel[1]?.body))).toMatchObject({ expected_version: 5, change_reason: "计划撤回" })
  })

  it("shows the approved information page and its change record tab", async () => {
    render(
      <OrganizationDetailWorkspace
        token="synthetic-token"
        canAdmin
        organizationId={organizationId}
        initialEffectiveAt="2026-08-20"
      />,
    )

    expect(await screen.findByRole("heading", { name: "能效BG" })).toBeInTheDocument()
    expect(screen.getByText("部门路径：能效集团 / 能效BG")).toBeInTheDocument()
    expect(screen.getByText("能效电子科技有限公司")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "添加变更" })).toBeEnabled()
    expect(screen.getByRole("button", { name: "停用" })).toBeEnabled()

    fireEvent.click(screen.getByRole("tab", { name: "变更记录" }))

    expect(await screen.findByText("设立能效BG")).toBeInTheDocument()
    expect(screen.getByText("已生效")).toBeInTheDocument()
    fireEvent.click(screen.getByTitle("2"))
    expect(await screen.findByText("第二页历史记录")).toBeInTheDocument()
    expect(vi.mocked(fetch).mock.calls.some(([input]) => String(input).endsWith("/events?limit=50&offset=50"))).toBe(true)
  })

  it("reads the organization tree at the viewing timepoint", async () => {
    // Requirement: D-103 — 组织详情页按查看时点读取组织树与详情，并显示当前时点状态。
    render(
      <OrganizationDetailWorkspace
        token="synthetic-token"
        canAdmin
        organizationId={organizationId}
        initialEffectiveAt="2026-08-20"
      />,
    )

    expect(await screen.findByRole("heading", { name: "能效BG" })).toBeInTheDocument()
    expect(vi.mocked(fetch).mock.calls.some(([input]) => (
      String(input).endsWith("/organizations/tree?as_of=2026-08-20")
    ))).toBe(true)
    expect(screen.getAllByText("截至 2026-08-20").length).toBeGreaterThan(0)

    fireEvent.change(screen.getByLabelText("查看日期"), {
      target: { value: "2026-09-20" },
    })

    await waitFor(() => {
      expect(vi.mocked(fetch).mock.calls.some(([input]) => (
        String(input).endsWith("/organizations/tree?as_of=2026-09-20")
      ))).toBe(true)
    })
    expect(screen.getAllByText("截至 2026-09-20").length).toBeGreaterThan(0)
  })
})
