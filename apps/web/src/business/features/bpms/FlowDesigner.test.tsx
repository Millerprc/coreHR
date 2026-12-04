// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// BPMS-ACTIVATE-20261201: users choose enabled account labels; IDs remain persistence values.
import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { expect, it, vi } from "vitest"
import { FlowDesigner } from "./FlowDesigner"
import { canEditApprovalField, emptyDefinition, newField, newNode, transferDefinition } from "./designer"

it("searches fixed approver accounts and writes their IDs", async () => {
  const fetchSpy=vi.fn(async()=>Response.json({items:[{value:"account-uuid-1",label:"测试审批账号"}]}))
  vi.stubGlobal("fetch",fetchSpy)
  const onChange=vi.fn()
  render(<FlowDesigner token="test-token" value={{...emptyDefinition(),nodes:[newNode("approval","review")]}} onChange={onChange}/>)
  fireEvent.click(screen.getByText("审批：审批"))
  const input=screen.getByLabelText("办理账号")
  fireEvent.mouseDown(input)
  fireEvent.change(input,{target:{value:"测试"}})
  await waitFor(()=>expect(fetchSpy).toHaveBeenCalledWith(expect.stringContaining("/bpms/options/user?q="),expect.anything()))
  fireEvent.click(await screen.findByText("测试审批账号"))
  expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({nodes:[expect.objectContaining({assignee_ids:["account-uuid-1"]})]}))
},30_000)

it("keeps directory, snapshot and transfer fields readonly during approval", () => {
  for (const type of ["person","department","position","legal_entity","employment","agreement","contract","employee_type"] as const) {
    expect(canEditApprovalField("generic",newField(type))).toBe(false)
  }
  for (const key of ["current_organization","current_position"]) {
    expect(canEditApprovalField("generic",{...newField("text"),key})).toBe(false)
  }
  for (const field of transferDefinition().fields) expect(canEditApprovalField("transfer",field)).toBe(false)
  expect(canEditApprovalField("generic",{...newField("text"),readonly:true})).toBe(false)
  expect(canEditApprovalField("generic",newField("text"))).toBe(true)
  expect(canEditApprovalField("transfer",newField("text"))).toBe(false)
  for (const adapter of ["preboarding","onboarding","confirmation","intern_conversion","outsource_conversion","secondment","concurrent_assignment","termination","handover","contract_signing","contract_renewal"] as const) expect(canEditApprovalField(adapter,newField("text"))).toBe(false)

  render(<FlowDesigner token="test-token" value={{...emptyDefinition(),nodes:[{...newNode("approval","review"),assignee_kind:"hrg"}],fields:[{...newField("person"),label:"员工"}]}} onChange={vi.fn()}/>)
  fireEvent.click(screen.getByText("审批：审批"))
  expect(screen.getByText(/目录关联请在发起时填写/)).toBeInTheDocument()
  fireEvent.mouseDown(screen.getByLabelText("员工字段权限"))
  expect(screen.getByText("可编辑").closest(".ant-select-item-option")).toHaveClass("ant-select-item-option-disabled")
})

it("BPMS-SCENARIOS-20261201 exposes simulated signing with readonly permissions", () => {
  render(<FlowDesigner token="test-token" value={{...emptyDefinition(),nodes:[newNode("simulated_signature","sign")],fields:[{...newField("text"),label:"协议内容"}]}} onChange={vi.fn()}/>)
  expect(screen.getByText("添加模拟签署")).toBeInTheDocument()
  fireEvent.click(screen.getByText("模拟签署：模拟签署"))
  expect(screen.getByText(/仅模拟签署，不产生真实电子签名/)).toBeInTheDocument()
  fireEvent.mouseDown(screen.getByLabelText("协议内容字段权限"))
  expect(screen.getByText("可编辑").closest(".ant-select-item-option")).toHaveClass("ant-select-item-option-disabled")
})
