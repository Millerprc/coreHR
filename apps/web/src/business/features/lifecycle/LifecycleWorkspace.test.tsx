// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { LifecycleWorkspace } from "./LifecycleWorkspace"
import { WorkflowPanel } from "./WorkflowPanel"


const page = (items: readonly unknown[]) => ({ items, total: items.length, limit: 200, offset: 0 })


describe("LifecycleWorkspace", () => {
  beforeEach(() => vi.restoreAllMocks())

  it("pages only this ledger and processes due events only on explicit action", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, _options?: RequestInit) => {
      const path = String(input)
      if (path.includes("hr-events/process?section=movement")) return Response.json({
        processed_ids: ["event-2"], failed: [{ event_id: "event-3", error: "test error" }],
      })
      if (path.includes("hr-events?section=movement")) return Response.json({ ...page([{
        id: "event-1",
        event_number: path.endsWith("offset=20") ? "E0000000021" : "E0000000001",
        event_type: "TRANSFER",
        object_type: "employment",
        object_id: "employment-1",
        effective_date: "2026-08-10",
        status: "pending_approval",
        source: "api",
        reason: "Synthetic transfer",
        before_payload: {},
        planned_payload: {},
        actual_payload: {},
        workflow_instance_id: null,
        related_event_id: null,
        attempts: 0,
        last_error: null,
        executed_at: null,
        version: 1,
      }]), total: 21 })
      return Response.json({}, { status: 404 })
    })
    vi.stubGlobal("fetch", fetchMock)
    render(<LifecycleWorkspace token="synthetic-token" canAdmin section="movement" />)
    const eventRow = (await screen.findByText("E0000000001")).closest("tr")!
    expect(within(eventRow).getByText("发起审批").closest("button")).not.toBeNull()
    expect(screen.queryByText("流程与表单")).not.toBeInTheDocument()
    fireEvent.click(screen.getByTitle("2"))
    expect(await screen.findByText("E0000000021")).toBeInTheDocument()
    expect(fetchMock.mock.calls.every(([url, options]) =>
      String(url).includes("hr-events?section=movement&limit=20") && options?.method === "GET")).toBe(true)
    fireEvent.click(screen.getByText("处理本类到期事件"))
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/lifecycle/hr-events/process?section=movement", expect.objectContaining({ method: "POST" })))
    expect(await screen.findByText("本类到期事件：已处理 1 条，失败 1 条。")).toBeInTheDocument()
  })

  it("does not fetch admin records for non-admins", () => {
    const fetchMock = vi.fn()
    vi.stubGlobal("fetch", fetchMock)
    render(<LifecycleWorkspace token="synthetic-token" canAdmin={false} section="onboarding" />)
    expect(screen.getByText(/业务台账仅对管理员开放/)).toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it("retains historical templates without loading or duplicating workbench tasks", async () => {
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const path = String(input)
      if (path.includes("/workflows/definitions")) return Response.json(page([{
        id: "definition-1",
        code: "TRANSFER_APPROVAL",
        name: "调动审批",
        category: "hr_event",
        status: "active",
        active_version: 1,
        description: null,
        created_at: "2026-08-09T00:00:00Z",
        updated_at: "2026-08-09T00:00:00Z",
      }]))
      if (path.includes("/workflow-instances")) return Response.json(page([]))
      if (path.includes("/workflow-tasks")) return Response.json(page([{
        id: "task-1",
        workflow_instance_id: "instance-1",
        node_code: "APPROVE",
        sign_mode: "any",
        assignee_type: "role",
        assignee_ref: "HR_ADMIN",
        status: "pending",
        decision: null,
        comment: null,
        decided_by: null,
        decided_at: null,
      }]))
      return Response.json({}, { status: 404 })
    }))

    render(<WorkflowPanel token="synthetic-token" canAdmin readOnlyTemplates />)
    expect(await screen.findByText("TRANSFER_APPROVAL")).toBeInTheDocument()
    expect(screen.queryByText("审批待办")).not.toBeInTheDocument()
    expect(vi.mocked(fetch).mock.calls.some(([url])=>String(url).includes("/workflow-tasks"))).toBe(false)
    expect(screen.queryByText("新建流程模板")).not.toBeInTheDocument()
  }, 30_000)
})
