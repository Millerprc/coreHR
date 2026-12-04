// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { act, fireEvent, render, screen, within } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { HeadcountSnapshotHistory } from "./HeadcountSnapshotHistory"
import { workforceApi } from "./api"
import type { HeadcountSnapshotBatch, Page } from "./types"

vi.mock("./api", () => ({ workforceApi: { snapshotBatches: vi.fn(), snapshotLines: vi.fn() } }))

const first: HeadcountSnapshotBatch = {
  id: "v1", snapshot_type: "month_start", period_month: "2026-12-01", boundary_at: "2026-11-30T16:00:00Z",
  timezone: "Asia/Shanghai", created_at: "2026-12-01T12:00:00Z", rule_version: "r1", status: "completed",
  version: 1, reason: "首次保存", parent_batch_id: null, row_count: 1,
}
const second = { ...first, id: "v2", version: 2, reason: "调整编制", parent_batch_id: first.id }
const props = { token: "test", month: "2026-12", canAdmin: true, onRevise: vi.fn(), refreshKey: 0 }
const paged = <T,>(items: T[], total = items.length): Page<T> => ({ items, total, limit: 20, offset: 0 })

describe("月度快照历史", () => {
  beforeEach(() => vi.resetAllMocks())

  it("浏览器不能转换批次时区时保留原始时间，列表仍可打开", async () => {
    vi.mocked(workforceApi.snapshotBatches).mockResolvedValue(paged([{ ...first, timezone: "Legacy/Unsupported" }]))
    render(<HeadcountSnapshotHistory {...props} />)
    expect(await screen.findByText(first.boundary_at + "（原始时刻）")).toBeVisible()
    expect(screen.getByRole("button", { name: "查看明细" })).toBeEnabled()
  })

  it("从对应版本打开固化明细、沿用筛选，将原批次传给修订表单", async () => {
    vi.mocked(workforceApi.snapshotBatches).mockResolvedValue(paged([second, first]))
    vi.mocked(workforceApi.snapshotLines).mockResolvedValue(paged([{
      id: "detail-1", organization_code: "ORG-1", job_code: "JOB-1", planned_count: "8.50", plan_version: 3, person_count: 7,
    }]))
    render(<HeadcountSnapshotHistory {...props} organizationId="org" jobId="job" organizationNames={new Map([["ORG-1", "测试部门"]])} />)
    const row = (await screen.findByText("首次保存")).closest("tr")!
    expect(workforceApi.snapshotBatches).toHaveBeenCalledWith("test", "2026-12", 20, 0)
    fireEvent.click(within(row).getByRole("button", { name: "查看明细" }))
    const detail = await screen.findByRole("dialog")
    expect(await within(detail).findByText("8.50")).toBeVisible()
    expect(within(detail).getByText("测试部门（ORG-1）")).toBeVisible()
    expect(within(detail).getByText("JOB-1")).toBeVisible()
    expect(within(detail).getByText("V3")).toBeVisible()
    expect(workforceApi.snapshotLines).toHaveBeenCalledWith("test", "v1", 20, 0, "org", "job")
    fireEvent.click(within(detail).getByRole("button", { name: /close|关闭/i }))
    fireEvent.click(within(row).getByRole("button", { name: "修订" }))
    expect(props.onRevise).toHaveBeenCalledWith(first)
  })

  it("查询失败可重试；无管理权限时可以翻页查看但不可修订", async () => {
    vi.mocked(workforceApi.snapshotBatches).mockRejectedValueOnce(new Error("读取失败"))
      .mockResolvedValueOnce(paged([first], 21)).mockResolvedValueOnce(paged([second], 21))
    render(<HeadcountSnapshotHistory {...props} canAdmin={false} />)
    expect(await screen.findByText("读取失败")).toBeVisible()
    fireEvent.click(screen.getByRole("button", { name: /重\s*试/ }))
    expect(await screen.findByText("首次保存")).toBeVisible()
    expect(screen.queryByRole("button", { name: "修订" })).toBeNull()
    fireEvent.click(screen.getByTitle("2"))
    expect(await screen.findByText("调整编制")).toBeVisible()
    expect(workforceApi.snapshotBatches).toHaveBeenLastCalledWith("test", "2026-12", 20, 20)
  })

  it("切换月份后忽略上一月延迟响应", async () => {
    let settle!: (data: Page<HeadcountSnapshotBatch>) => void
    vi.mocked(workforceApi.snapshotBatches).mockReturnValueOnce(new Promise(resolve => { settle = resolve }))
      .mockResolvedValueOnce(paged([]))
    const view = render(<HeadcountSnapshotHistory {...props} />)
    view.rerender(<HeadcountSnapshotHistory {...props} month="2027-01" />)
    await screen.findByText("该月尚无快照批次")
    await act(async () => { settle(paged([first])) })
    expect(screen.queryByText("首次保存")).not.toBeInTheDocument()
    expect(await screen.findByText("该月尚无快照批次")).toBeVisible()
  })
})
