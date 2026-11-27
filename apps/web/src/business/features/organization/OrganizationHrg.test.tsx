// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, expect, it, vi } from "vitest"
import { OrganizationInlineEditor } from "./OrganizationInlineEditor"
import { OrganizationVersionDrawer } from "./OrganizationVersionDrawer"
import { organizationApi } from "./api"

afterEach(() => vi.restoreAllMocks())
const people = [1, 2, 3, 4].map((n) => ({ id: `p${n}`, display_name: `合成HRG${n}` }))
const types = [{ id: "kind", code: "DEPT", name: "部门", is_active: true, sort_order: 1 }]

it("validates the three-person HRG limit separately from leaders", async () => {
  const onSave = vi.fn()
  render(<OrganizationInlineEditor mode="edit" initial={{ name: "部门", organization_type_id: "kind", effective_date: "2026-01-01", leader_person_ids: [], hrg_person_ids: people.map((p) => p.id) }} types={types} organizations={[]} people={people} legalEntities={[]} saving={false} error={null} onSave={onSave} onCancel={vi.fn()} />)
  fireEvent.click(screen.getByRole("button", { name: /保\s*存/ }))
  expect(await screen.findByText("HRG最多选择三人")).toBeInTheDocument()
  expect(onSave).not.toHaveBeenCalled()
})

it("submits an explicit empty HRG list without clearing leaders", async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  render(<OrganizationInlineEditor mode="edit" initial={{ name: "部门", organization_type_id: "kind", effective_date: "2026-01-01", leader_person_ids: ["p1"], hrg_person_ids: [] }} types={types} organizations={[]} people={people} legalEntities={[]} saving={false} error={null} onSave={onSave} onCancel={vi.fn()} />)
  fireEvent.click(screen.getByRole("button", { name: /保\s*存/ }))
  await waitFor(() => expect(onSave).toHaveBeenCalledWith(expect.objectContaining({ hrg_person_ids: [], leader_person_ids: ["p1"] })))
})

it("treats selecting then clearing HRG back to its initial empty value as an explicit change", async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  render(<OrganizationInlineEditor mode="change" initial={{ name: "部门", organization_type_id: "kind", effective_date: "2099-01-01", change_reason: "清空未来HRG", leader_person_ids: ["p1"], hrg_person_ids: [] }} types={types} organizations={[]} people={people} legalEntities={[]} saving={false} error={null} onSave={onSave} onCancel={vi.fn()} />)
  const input = screen.getByLabelText("HRG（最多三人）")
  fireEvent.mouseDown(input)
  fireEvent.click(await screen.findByText("合成HRG2 (p2)"))
  const clear = input.closest(".ant-form-item")!.querySelector(".ant-select-clear")!
  expect(clear).not.toBeNull()
  fireEvent.mouseDown(clear)
  fireEvent.click(screen.getByRole("button", { name: /保\s*存/ }))
  await waitFor(() => expect(onSave).toHaveBeenCalledWith(expect.objectContaining({ hrg_person_ids: [], __hrgTouched: true, leader_person_ids: ["p1"] })))
})

it("preserves target-date HRG when the legacy version drawer does not edit it", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({ items: people, total: 4 })))
  vi.spyOn(organizationApi, "relations").mockResolvedValue({ effective_at: "2099-01-01", legal_entity_ids: [], legal_entity_version: 1, leader_person_ids: [], leader_version: 1, hrg_person_ids: ["p2"], bp_membership_ids: [] })
  const onSave = vi.fn().mockResolvedValue(undefined)
  const current = { id: "org", code: "ORG", name: "部门", organization_type_id: "kind", organization_type_name: "部门", organization_type_code: "DEPT", parent_organization_id: "parent", parent_organization_code: "P", country_code: "CN", status: "active", effective_from: "2020-01-01", effective_to: null, version: 1, planned_events: [] }
  render(<OrganizationVersionDrawer token="synthetic" open mode="version" current={current} types={types} organizations={[]} saving={false} onClose={vi.fn()} onSave={onSave} />)
  await waitFor(() => expect(screen.getByRole("button", { name: /保\s*存/ })).toBeEnabled())
  fireEvent.change(screen.getByLabelText("未来生效日期"), { target: { value: "2099-01-01" } })
  fireEvent.change(screen.getByLabelText("变更原因"), { target: { value: "更新名称" } })
  await waitFor(() => expect(screen.getByRole("button", { name: /保\s*存/ })).toBeEnabled())
  await waitFor(() => expect(organizationApi.relations).toHaveBeenLastCalledWith("synthetic", "org", "2099-01-01"))
  fireEvent.submit(screen.getByLabelText("变更原因").closest("form")!)
  await waitFor(() => expect(onSave).toHaveBeenCalledOnce())
  expect(onSave.mock.calls[0][0]).not.toHaveProperty("hrg_person_ids")
  expect(organizationApi.relations).toHaveBeenLastCalledWith("synthetic", "org", "2099-01-01")
})
