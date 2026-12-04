// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import {fireEvent,render,screen,waitFor,within} from "@testing-library/react"
import {afterEach,expect,it,vi} from "vitest"
import {ResumeScreeningPage} from "./ResumeScreeningPage"

const detail={application_id:"a",candidate_name:"测试候选人",job_title:"测试职位",application_status:"screening",attempt_no:1,
  applied_at:"2026-12-02T17:00:00Z",resume:{kind:"online",name:"在线简历",online:{name:"测试候选人",experience:"投递时留存的经历"}},
  can_edit:true,reviewers:[{person_id:"r",name:"评估人甲",roles:["leader"],status:"pending",is_self:true}],own_review:null,levels:[{code:"TEST",name:"测试职级"}]}
afterEach(()=>vi.unstubAllGlobals())
it("keeps skill, management and remarks separate plain text fields and submits only this review",async()=>{
  const fetcher=vi.fn(async(url:RequestInfo|URL,init?:RequestInit)=>{
    if(String(url).endsWith("/submit"))return Response.json({...JSON.parse(String(init?.body)),status:"submitted"})
    return Response.json(detail)
  })
  vi.stubGlobal("fetch",fetcher)
  const {container}=render(<ResumeScreeningPage applicationId="a" token="demo"/>)
  expect(await screen.findByText("投递时留存的经历")).toBeInTheDocument()
  expect(container.querySelectorAll("textarea")).toHaveLength(3)
  expect(container.querySelector("[contenteditable=true]")).toBeNull()
  fireEvent.click(screen.getByRole("button",{name:"提交评估"}))
  expect(await screen.findByText(/请完成两项能力评分/)).toBeVisible()
  for(const [label,n] of [["专业技能","4"],["管理能力","3"]]){
    fireEvent.click(within(screen.getByLabelText(label+"评分")).getByRole("radio",{name:n}))
    fireEvent.change(screen.getByLabelText(label+"说明"),{target:{value:label+"\n说明"}})
  }
  fireEvent.change(screen.getByLabelText("备注"),{target:{value:"纯文本备注"}})
  fireEvent.click(screen.getByRole("radio",{name:"待定"}))
  fireEvent.click(screen.getByRole("button",{name:"提交评估"}))
  await screen.findByText("评估已提交。")
  const [url,init]=fetcher.mock.lastCall!
  expect(url).toBe("/api/v1/lifecycle/resume-screenings/a/submit")
  expect(JSON.parse(String(init?.body))).toMatchObject({skill_score:4,management_score:3,skill_notes:"专业技能\n说明",management_notes:"管理能力\n说明",remarks:"纯文本备注",match_result:"undecided"})
  expect(screen.queryByRole("button",{name:"提交评估"})).toBeNull()
})
it("shows no grading controls for a read-only viewer",async()=>{
  vi.stubGlobal("fetch",async()=>Response.json({...detail,reviewers:[],can_edit:false}))
  render(<ResumeScreeningPage applicationId="a" token="demo"/>)
  expect(await screen.findByText("投递时留存的经历")).toBeVisible()
  expect(screen.queryByRole("button",{name:"保存草稿"})).toBeNull()
})
it("drops the prior snapshot immediately on application switch, even if the new request is denied",async()=>{
  vi.stubGlobal("fetch",async(url:string)=>url.endsWith("/a")?Response.json(detail):Response.json({message:"没有权限"},{status:403}))
  const {rerender}=render(<ResumeScreeningPage applicationId="a" token="demo"/>)
  await screen.findByText("投递时留存的经历")
  rerender(<ResumeScreeningPage applicationId="b" token="demo"/>)
  expect(screen.queryByText("投递时留存的经历")).toBeNull()
  await waitFor(()=>expect(screen.getByText("没有权限")).toBeVisible())
})
