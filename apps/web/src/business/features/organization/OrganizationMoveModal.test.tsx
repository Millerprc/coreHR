// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { organizationApi } from "./api"
import { OrganizationMoveModal } from "./OrganizationMoveModal"
import type { Organization, OrganizationTreeNode } from "./types"
import { localDate } from "./view-date"

const source: OrganizationTreeNode = { id: "source", name: "测试部门", code: "TEST1", organization_type_code: "DEPT", status: "active", children: [] }
const target: OrganizationTreeNode = { ...source, id: "target", name: "目标部门", code: "TEST2" }
const current: Organization = {
  ...source, organization_type_id: "type", organization_type_name: "部门",
  parent_organization_id: "root", parent_organization_code: "ROOT", country_code: "CN",
  version: 1, aggregate_version: 1, edit_token: "snapshot-token",
  effective_from: "2020-01-01", effective_to: null, planned_events: [],
}

afterEach(() => vi.restoreAllMocks())

async function setup(detail = current) {
  const read = vi.spyOn(organizationApi, "organization").mockResolvedValue(detail)
  const write = vi.spyOn(organizationApi, "scheduleVersion").mockResolvedValue({})
  const onCancel = vi.fn()
  const onDone = vi.fn()
  render(<OrganizationMoveModal token="synthetic-token" source={source} target={target} onCancel={onCancel} onDone={onDone} />)
  await waitFor(() => expect(screen.getByLabelText("生效日期")).toHaveValue(detail.planned_events.length ? "2090-01-02" : localDate()))
  return { read, write, onCancel, onDone }
}

function submit() {
  fireEvent.change(screen.getByLabelText("变更原因"), { target: { value: "  组织调整  " } })
  fireEvent.click(screen.getByRole("button", { name: "确认变更" }))
}

describe("OrganizationMoveModal", () => {
  it("cancels without writing", async () => {
    const { write, onCancel } = await setup()
    fireEvent.click(screen.getByRole("button", { name: /取\s*消/ }))
    expect(onCancel).toHaveBeenCalledOnce()
    expect(write).not.toHaveBeenCalled()
  })

  it("requires a non-blank reason", async () => {
    const { write } = await setup()
    fireEvent.change(screen.getByLabelText("变更原因"), { target: { value: "   " } })
    fireEvent.click(screen.getByRole("button", { name: "确认变更" }))
    expect(await screen.findByText("请填写变更原因")).toBeInTheDocument()
    expect(write).not.toHaveBeenCalled()
  })

  it("changes only parent and preserves effective snapshot fields and relationships", async () => {
    const { write, onDone } = await setup()
    submit()
    await waitFor(() => expect(onDone).toHaveBeenCalledWith(localDate()))
    expect(write).toHaveBeenCalledWith("synthetic-token", "source", {
      name: current.name, organization_type_id: "type", country_code: "CN", status: "active",
      parent_organization_id: "target", effective_date: localDate(), edit_token: "snapshot-token",
      command: { expected_version: 1, idempotency_key: expect.any(String), change_reason: "组织调整" },
    })
  })

  it("appends after future plans and uses future values, not current fields", async () => {
    const plan = { id: "event", organization_id: "source", event_type: "VERSION_CHANGE", effective_date: "2090-01-01", status: "planned", payload: {}, expected_version: 1, idempotency_key: "key", change_reason: "原计划", applied_at: null, cancelled_at: null }
    const { read, write, onDone } = await setup({ ...current, aggregate_version: 2, planned_events: [plan] })
    read.mockResolvedValue({ ...current, aggregate_version: 2, name: "未来部门名", country_code: "US", organization_type_id: "future-type" })
    submit()
    await waitFor(() => expect(onDone).toHaveBeenCalledWith("2090-01-02"))
    expect(read).toHaveBeenLastCalledWith("synthetic-token", "source", "2090-01-02")
    expect(write).toHaveBeenCalledWith("synthetic-token", "source", expect.objectContaining({ name: "未来部门名", country_code: "US", organization_type_id: "future-type", command: expect.objectContaining({ expected_version: 2 }) }))
  })

  it("rejects historical effective dates", async () => {
    const { write } = await setup()
    fireEvent.change(screen.getByLabelText("生效日期"), { target: { value: "2020-01-01" } })
    submit()
    expect(await screen.findByText(`生效日期不得早于 ${localDate()}`)).toBeInTheDocument()
    expect(write).not.toHaveBeenCalled()
  })

  it.each([{ aggregate_version: 2 }, { edit_token: "changed" }])("requires reconfirmation after concurrent change %s", async (change) => {
    const { read, write, onDone } = await setup()
    read.mockResolvedValue({ ...current, ...change })
    submit()
    expect(await screen.findByText("部门已被其他操作修改，请关闭后重新拖动确认")).toBeInTheDocument()
    expect(write).not.toHaveBeenCalled()
    expect(onDone).not.toHaveBeenCalled()
  })

  it("keeps the dialog and inputs when the server rejects the new hierarchy", async () => {
    const { write, onDone } = await setup()
    write.mockRejectedValue(new Error("目标上级在生效日期不可用"))
    submit()
    expect(await screen.findByText("目标上级在生效日期不可用")).toBeInTheDocument()
    expect(screen.getByLabelText("变更原因")).toHaveValue("  组织调整  ")
    expect(onDone).not.toHaveBeenCalled()
  })
})
