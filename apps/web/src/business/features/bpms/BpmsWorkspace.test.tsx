// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// PLT-HOME: 流程中心测试表单与流程配置；个人事项独立在工作台测试。
import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { beforeEach, expect, it, vi } from "vitest"
import { BpmsWorkspace } from "./BpmsWorkspace"
import { bpmsApi } from "./api"
import { emptyDefinition, transferDefinition } from "./designer"

beforeEach(() => {
  vi.restoreAllMocks()
  vi.spyOn(bpmsApi, "versions").mockResolvedValue({items:[]})
  vi.spyOn(bpmsApi, "scenarios").mockResolvedValue({items:[{code:"transfer",name:"调动流程",domain:"lifecycle",description:"按生效日期调整任职",definition:transferDefinition()},{code:"preboarding",name:"预入职流程",domain:"lifecycle",description:"审批通过创建待入职",definition:{...emptyDefinition(),adapter:"preboarding",name:"预入职流程"}}]})
  vi.spyOn(bpmsApi, "tasks").mockResolvedValue({items:[]})
  vi.spyOn(bpmsApi, "submissions").mockResolvedValue({items:[]})
})

it("opens form fields, approval permissions and branches from the main entry", async () => {
  render(<BpmsWorkspace token="test-token" canAdmin />)
  await waitFor(()=>expect(bpmsApi.scenarios).toHaveBeenCalled())
  fireEvent.mouseDown(screen.getByLabelText("从业务场景创建"))
  fireEvent.click(await screen.findByText("调动流程"))
  expect(await screen.findByText("字段组件")).toBeInTheDocument()
  expect(screen.queryByText("附件")).not.toBeInTheDocument()
  expect(screen.queryByText("基础资料")).not.toBeInTheDocument()
  fireEvent.click(screen.getByText("流程设计"))
  fireEvent.click(screen.getByText("审批：部门负责人审批"))
  expect(screen.getByText("办理人来源")).toBeInTheDocument()
  expect(screen.getByText("字段权限：未指定的字段默认只读。")).toBeInTheDocument()
  expect(screen.getByText("连线与分支")).toBeInTheDocument()
  expect(screen.getByText("添加条件分支")).toBeInTheDocument()
  expect(screen.queryByText("添加抄送")).not.toBeInTheDocument()
}, 30_000)

it("does not show or request personal queues in the process center", async () => {
  render(<BpmsWorkspace token="approver-token" canAdmin={false} />)
  expect(await screen.findByText("待办与本人发起的申请请在工作台查看。")).toBeInTheDocument()
  for(const call of [bpmsApi.versions,bpmsApi.scenarios,bpmsApi.tasks,bpmsApi.submissions])expect(call).not.toHaveBeenCalled()
  for(const text of ["新建流程","我的待办","我的申请","表单与流程版本"]) expect(screen.queryByText(text)).not.toBeInTheDocument()
})

it("keeps the draft open when saving fails and never claims success", async () => {
  vi.spyOn(bpmsApi,"create").mockRejectedValue(new Error("流程编码已存在，请修改编码"))
  render(<BpmsWorkspace token="test-token" canAdmin />)
  fireEvent.click(await screen.findByText("新建流程"))
  fireEvent.click(await screen.findByText("保存草稿"))
  expect(await screen.findByText("流程编码已存在，请修改编码")).toBeInTheDocument()
  expect(screen.getByText("表单与流程设计")).toBeInTheDocument()
  expect(screen.queryByText("草稿已保存")).not.toBeInTheDocument()
})

it("refreshes versions only after a server-confirmed draft save", async () => {
  const version={id:"version-1",code:"test",version:1,revision:1,status:"draft",definition:{...emptyDefinition(),code:"test",name:"测试流程"}}
  vi.spyOn(bpmsApi,"create").mockResolvedValue(version)
  render(<BpmsWorkspace token="test-token" canAdmin />)
  fireEvent.click(await screen.findByText("新建流程"))
  vi.mocked(bpmsApi.versions).mockResolvedValue({items:[version]})
  fireEvent.click(await screen.findByText("保存草稿"))
  expect(await screen.findByText("草稿已保存")).toBeInTheDocument()
  await waitFor(()=>expect(bpmsApi.versions).toHaveBeenCalledTimes(2))
})


// BPMS-SCENARIOS-20261201: catalog templates replace only after confirmation and never invent future modules.
it("requires explicit confirmation before replacing a configured scenario", async () => {
  render(<BpmsWorkspace token="test-token" canAdmin />)
  await waitFor(()=>expect(bpmsApi.scenarios).toHaveBeenCalled())
  fireEvent.mouseDown(screen.getByLabelText("从业务场景创建"))
  fireEvent.click(await screen.findByText("调动流程"))
  expect(await screen.findByText("* 员工 · 员工")).toBeInTheDocument()
  fireEvent.mouseDown(screen.getByLabelText("业务场景"))
  const choices=await screen.findAllByText("预入职流程")
  // The first portal belongs to the now-closed template picker; the editor owns the latest portal.
  fireEvent.click(choices[choices.length-1])
  expect((await screen.findAllByText("替换当前表单与流程配置？")).length).toBeGreaterThan(0)
  fireEvent.click(screen.getByText("保留当前"))
  expect(screen.getByText("* 员工 · 员工")).toBeInTheDocument()
  expect(screen.queryByText("考勤流程")).not.toBeInTheDocument()
})

it("reports a scenario catalog failure instead of offering hardcoded templates", async () => {
  vi.mocked(bpmsApi.scenarios).mockRejectedValue(new Error("业务场景加载失败"))
  render(<BpmsWorkspace token="test-token" canAdmin />)
  expect(await screen.findByText("业务场景加载失败")).toBeInTheDocument()
  expect(screen.getByLabelText("从业务场景创建")).toBeDisabled()
})

