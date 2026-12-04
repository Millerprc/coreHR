// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { HeadcountWorkspace } from "./HeadcountWorkspace"


describe("HeadcountWorkspace", () => {
  beforeEach(() => vi.restoreAllMocks())

  it("上海月初凌晨按新月和新日查询编制", async () => {
    vi.useFakeTimers({toFake:["Date"]})
    vi.setSystemTime(new Date("2026-11-30T16:30:00Z"))
    vi.stubGlobal("fetch", vi.fn(async (url: RequestInfo | URL) =>
      Response.json(String(url).includes("/tree") ? [] : {items: [], total: 0})))
    try {
      render(<HeadcountWorkspace token="synthetic" canAdmin />)
      expect(screen.getByLabelText("编制年月")).toHaveValue("2026-12")
      expect(screen.getByLabelText("统计日期")).toHaveValue("2026-12-01")
      await waitFor(() => expect(fetch).toHaveBeenCalled())
    } finally { vi.useRealTimers() }
  })

  it("从历史批次修订，继承原始时区和时刻，不要求输入 ID，保存后刷新批次", async () => {
    const batch = {
      id: "70000000-0000-0000-0000-000000000012", snapshot_type: "month_start", period_month: "2026-05-01",
      timezone: "Asia/Kathmandu", boundary_at: "2026-04-30T18:15:00Z", rule_version: "rule-2",
      version: 1, parent_batch_id: null, status: "completed", reason: "首版", row_count: 0,
      created_at: "2026-05-01T04:00:00Z",
    }
    const listReads: string[] = []
    const writes: unknown[] = []
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input), "http://localhost")
      if (url.pathname.endsWith("/tree")) return Response.json([])
      if (url.pathname.endsWith("/headcount-snapshots")) {
        if (init?.method === "POST") {
          writes.push(JSON.parse(String(init.body)))
          return Response.json({ ...batch, version: 2 })
        }
        listReads.push(url.searchParams.get("period_month") ?? "")
        return Response.json({ items: [batch], total: 1, limit: 20, offset: 0 })
      }
      return Response.json({ items: [], total: 0, limit: 20, offset: 0 })
    }))
    render(<HeadcountWorkspace token="synthetic" canAdmin />)
    fireEvent.change(screen.getByLabelText("编制年月"), { target: { value: "2026-05" } })
    fireEvent.click(screen.getByRole("tab", { name: "月度快照" }))
    fireEvent.click(await screen.findByRole("button", { name: /^修\s*订$/ }))
    const dialog = await screen.findByRole("dialog")
    expect(within(dialog).getByText("修订月度快照")).toBeInTheDocument()
    expect(within(dialog).queryByLabelText(/批次ID/)).not.toBeInTheDocument()
    expect(within(dialog).getByLabelText("规则版本")).toHaveValue("rule-2")
    expect(writes).toHaveLength(0)
    const readsBeforeSave = listReads.length
    fireEvent.change(within(dialog).getByLabelText("修订原因"), { target: { value: "更正五月编制" } })
    fireEvent.click(within(dialog).getByRole("button", { name: /保\s*存/ }))
    await waitFor(() => expect(writes).toEqual([{
      snapshot_type: "month_start", period_month: "2026-05-01", timezone: "Asia/Kathmandu",
      boundary_at: batch.boundary_at, parent_batch_id: batch.id, rule_version: "rule-2", reason: "更正五月编制",
    }]))
    await waitFor(() => expect(listReads.length).toBeGreaterThan(readsBeforeSave))
    expect(listReads.at(-1)).toBe("2026-05-01")
  })

  it("shows plan, current, snapshot average and freeze as one result", async () => {
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const path = String(input)
      if (path.endsWith("/organizations/tree")) return Response.json([])
      if (path.includes("/workforce/job-dimensions")) return Response.json({ items: [], total: 0, limit: 500, offset: 0 })
      if (path.includes("/workforce/jobs")) return Response.json({ items: [], total: 0, limit: 200, offset: 0 })
      if (path.includes("/workforce/headcount-results")) return Response.json({
        period_month: "2026-08-01",
        as_of: "2026-08-15",
        items: [{
          organization_id: "70000000-0000-0000-0000-000000000001",
          organization_code: "730001",
          job_id: "71000000-0000-0000-0000-000000000001",
          job_code: "JOB-1",
          job_name: "合成职务",
          period_month: "2026-08-01",
          planned_count: "10.00",
          plan_version: 2,
          current_count: 8,
          variance: "2.00",
          month_start_count: 7,
          month_end_count: 9,
          average_count: "8.00",
          frozen: true,
        }],
      })
      if (path.includes("/workforce/occupancy-rules") || path.includes("/workforce/headcount-freezes")) {
        return Response.json({ items: [], total: 0, limit: 200, offset: 0 })
      }
      return Response.json({}, { status: 404 })
    }))

    render(<HeadcountWorkspace token="synthetic-token" canAdmin />)

    expect(await screen.findByText("合成职务 (JOB-1)")).toBeInTheDocument()
    expect(screen.getByText("8.00")).toBeInTheDocument()
    expect(screen.getByText("已冻结")).toBeInTheDocument()

    // Requirement (2026-11-30): 移除重复的职务体系入口，保留全部编制标签与职位筛选数据。
    expect(screen.queryByRole("tab", { name: "职务体系" })).not.toBeInTheDocument()
    expect(screen.getAllByRole("tab").map((tab) => tab.textContent)).toEqual([
      "编制与人数结果", "占编规则 0", "冻结 0", "月度快照",
    ])
    fireEvent.click(screen.getByRole("tab", { name: "占编规则 0" }))
    expect(await screen.findByRole("button", { name: "新增规则版本" })).toBeInTheDocument()
    fireEvent.click(screen.getByRole("tab", { name: "冻结 0" }))
    expect(await screen.findByRole("button", { name: "新增冻结" })).toBeInTheDocument()
    fireEvent.click(screen.getByRole("tab", { name: "月度快照" }))
    expect(await screen.findByRole("button", { name: "生成快照" })).toBeInTheDocument()
    expect(vi.mocked(fetch).mock.calls.some(([input]) => String(input).includes("/workforce/job-dimensions"))).toBe(false)
    expect(vi.mocked(fetch).mock.calls.some(([input]) => String(input).includes("/workforce/jobs"))).toBe(true)
  })
})
