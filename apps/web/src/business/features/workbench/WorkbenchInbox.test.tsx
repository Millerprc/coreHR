// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { beforeEach, expect, it, vi } from "vitest"
import { ApiClientError } from "../../client"
import { bpmsApi, type Submission } from "../bpms/api"
import { emptyDefinition, newField, newNode } from "../bpms/designer"
import { lifecycleApi } from "../lifecycle/api"
import { messagingApi } from "../messaging/api"
import * as inbox from "./api"
import { WorkbenchInbox } from "./WorkbenchInbox"

const base:inbox.InboxItem={id:"task:t",kind:"bpms",title:"合成审批",subtitle:"部门审批",received_at:"2026-12-02T17:04:00Z",task_id:"t",submission_id:"s",message_id:null,read_at:null,body:null}
const task={id:"t",node_code:"sign",assignee_id:"user",status:"pending",decision:null}
const submission:Submission={id:"s",version_id:"v",status:"pending",current_node:"sign",value_labels:{},
  definition:{...emptyDefinition(),fields:[{...newField("text"),key:"x",label:"签署内容"},{...newField("text"),key:"secret",label:"隐藏项"}],
    nodes:[{...newNode("simulated_signature","sign"),field_permissions:{x:"edit",secret:"hidden"}}]},
  values:{x:"签署文字",secret:"不可见"},tasks:[task]}
const page=(items:inbox.InboxItem[],total=items.length):inbox.InboxPage=>({items,total,task_count:1,unread_count:2,limit:20,offset:0})
const mount=(canLegacy=true)=>render(<WorkbenchInbox token="local" visible={["bpms"]} onNavigate={vi.fn()} canLegacy={canLegacy}/>)
beforeEach(()=>{window.history.replaceState(null,"","#dashboard");vi.restoreAllMocks();vi.spyOn(inbox,"fetchInbox").mockResolvedValue(page([base]))})

it("opens the pending tab from the sidebar reminder link, including a return from another tab",async()=>{
  window.history.replaceState(null,"","#dashboard?view=tasks")
  mount()
  await waitFor(()=>expect(inbox.fetchInbox).toHaveBeenCalledWith("local","tasks",1))
  fireEvent.click(screen.getByRole("tab",{name:"我的申请"}))
  expect(window.location.hash).toBe("#dashboard?view=applications")
  window.location.hash="dashboard?view=tasks"
  await waitFor(()=>expect(screen.getByRole("tab",{name:/待我处理/})).toHaveAttribute("aria-selected","true"))
})

it("shows the inbox and screening tabs, UTC+8 dates and only permitted shortcuts",async()=>{
  mount()
  expect(await screen.findByText("2026-12-03 01:04")).toBeVisible()
  expect(screen.getByRole("tab",{name:"我的简历筛选"})).toBeVisible()
  expect(screen.queryByText(/^(今天|昨天)$/)).toBeNull()
  expect(screen.queryByRole("button",{name:"员工档案"})).toBeNull()
  expect(screen.getByRole("button",{name:"流程中心"})).toBeEnabled()
  fireEvent.click(screen.getByRole("tab",{name:/待我处理/}))
  await waitFor(()=>expect(inbox.fetchInbox).toHaveBeenCalledWith("local","tasks",1))
})

it("opens assigned screenings directly without loading the admin application ledger",async()=>{
  const id="00000000-0000-4000-8000-000000000014"
  const fetch=vi.spyOn(globalThis,"fetch").mockResolvedValue(Response.json({items:[{
    application_id:id,candidate_name:"合成人员",job_title:"合成职位",applied_at:"2026-12-02T17:04:00Z",review_status:"draft"
  }],total:1}))
  window.history.replaceState(null,"","#dashboard?view=screening")
  mount(false)
  const link=await screen.findByRole("link",{name:"查看简历筛选：合成人员，合成职位"})
  expect(link).toHaveAttribute("href",`#resume-screening/${id}`)
  expect(link).toHaveAttribute("target","_blank")
  expect(screen.getByText("草稿")).toBeVisible()
  expect(inbox.fetchInbox).not.toHaveBeenCalled()
  expect(fetch.mock.calls.every(([path])=>String(path).startsWith("/api/v1/lifecycle/resume-screenings/mine?"))).toBe(true)
})

it("reads a notification and refreshes counts without submitting a decision",async()=>{
  const notification={...base,id:"message:m",kind:"message" as const,title:"办理结果",task_id:null,submission_id:null,message_id:"m",body:"已完成审批。"}
  vi.mocked(inbox.fetchInbox).mockImplementation(async(_,v)=>v==="unread"?page([notification]):page([]))
  const mark=vi.spyOn(messagingApi,"markRead").mockResolvedValue({} as Awaited<ReturnType<typeof messagingApi.markRead>>)
  const decide=vi.spyOn(bpmsApi,"decide")
  mount();fireEvent.click(screen.getByRole("tab",{name:/未读消息/}))
  fireEvent.click(await screen.findByRole("button",{name:"阅读：办理结果"}))
  expect(await screen.findByText("已完成审批。")).toBeVisible()
  await waitFor(()=>expect(mark).toHaveBeenCalledWith("local","m"))
  expect(decide).not.toHaveBeenCalled()
})

it("preserves signing rules, a failed decision and the opinion until a confirmed success",async()=>{
  vi.spyOn(bpmsApi,"submission").mockResolvedValue(submission)
  const decide=vi.spyOn(bpmsApi,"decide").mockRejectedValueOnce(new Error("暂时未保存")).mockResolvedValue({})
  mount();fireEvent.click(await screen.findByRole("button",{name:"办理：合成审批"}))
  expect(await screen.findByText(/此节点仅模拟签署/)).toBeVisible()
  expect(screen.getByDisplayValue("签署文字")).toBeDisabled()
  expect(screen.queryByText("隐藏项")).toBeNull()
  fireEvent.change(screen.getByRole("textbox",{name:"审批意见"}),{target:{value:"核对通过"}})
  fireEvent.click(screen.getByText("确认模拟签署"))
  expect(await screen.findByText("暂时未保存")).toBeVisible()
  expect(screen.getByDisplayValue("核对通过")).toBeEnabled()
  fireEvent.click(screen.getByText("确认模拟签署"))
  expect(await screen.findByText("审批已处理")).toBeVisible()
  expect(decide).toHaveBeenLastCalledWith("local","s","t","approve","核对通过",{})
})

it("opens only the applicant's read-only submissions from their paged tab",async()=>{
  const application={...base,id:"application:s",kind:"application" as const,title:"我的申请单",task_id:null}
  vi.mocked(inbox.fetchInbox).mockImplementation(async(_,view,p)=>view==="applications"?page(p===1?[application]:[{...application,title:"历史申请"}],21):page([]))
  vi.spyOn(bpmsApi,"submission").mockResolvedValue(submission)
  mount();fireEvent.click(screen.getByRole("tab",{name:"我的申请"}))
  fireEvent.click(await screen.findByTitle("2"))
  fireEvent.click(await screen.findByRole("button",{name:"查看：历史申请"}))
  expect(await screen.findByRole("dialog",{name:"历史申请"})).toBeVisible()
  expect(screen.queryByText("确认模拟签署")).toBeNull()
  expect(screen.queryByRole("textbox",{name:"审批意见"})).toBeNull()
})

it("does not retry a stale legacy decision, keeps the opinion and updates the list",async()=>{
  vi.mocked(inbox.fetchInbox).mockResolvedValue(page([{...base,kind:"legacy",submission_id:null}]))
  const decide=vi.spyOn(lifecycleApi,"decideTask").mockRejectedValue(new ApiClientError(new Response(null,{status:409}),{message:"已由其他人处理"}))
  mount();fireEvent.click(await screen.findByRole("button",{name:"办理：合成审批"}))
  const approve=await screen.findByRole("button",{name:/同\s*意/})
  expect(approve).toBeDisabled()
  fireEvent.change(screen.getByRole("textbox",{name:"审批意见"}),{target:{value:" 已核实 "}})
  fireEvent.click(approve)
  expect(await screen.findByText("已由其他人处理")).toBeVisible()
  expect(screen.getByRole("textbox",{name:"审批意见"})).toHaveValue(" 已核实 ")
  expect(screen.getByRole("textbox",{name:"审批意见"})).toBeDisabled()
  expect(approve).toBeDisabled()
  expect(decide).toHaveBeenCalledWith("local","t",{decision:"approve",comment:"已核实"})
})

it("does not offer legacy processing when the write entitlement is unavailable",async()=>{
  vi.mocked(inbox.fetchInbox).mockResolvedValue(page([{...base,kind:"legacy",submission_id:null}]))
  mount(false)
  expect(await screen.findByRole("button",{name:"办理：合成审批"})).toBeDisabled()
  expect(screen.getByText("需生命周期授权")).toBeVisible()
})
