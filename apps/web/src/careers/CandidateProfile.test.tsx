// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, expect, it, vi } from "vitest"
import { CandidateProfile } from "./CandidateProfile"

afterEach(()=>vi.unstubAllGlobals())
it("个人档案保存简历并提供应聘记录入口",async()=>{
  let name="",sent:Record<string,unknown>={}
  vi.stubGlobal("fetch",vi.fn(async(_url:string,init:RequestInit)=>{
    expect(new Headers(init.headers).get("Authorization")).toBe("Bearer candidate")
    if(init.method==="PUT"){sent=JSON.parse(String(init.body));name=(sent.basic as {legal_name:string}).legal_name;return new Response(null,{status:204})}
    return Response.json({display_name:name||"演示用户",phone:"136****1111",resume:null,legacy_resume:{name:"旧版姓名",experience:"旧版合并经历"},has_avatar:false,has_file:false})
  }))
  const onApplications=vi.fn()
  render(<CandidateProfile token="candidate" onExpired={()=>undefined} onApplications={onApplications}/>)
  fireEvent.click(await screen.findByRole("button",{name:/我的应聘记录/}))
  expect(onApplications).toHaveBeenCalledTimes(1)
  fireEvent.click(screen.getByRole("button",{name:/我的简历/}))
  expect(await screen.findByRole("region",{name:"简历预览"})).toHaveTextContent("旧版合并经历")
  fireEvent.click(screen.getByRole("button",{name:"编辑简历"}))
  expect(await screen.findByLabelText("法定姓名")).toHaveValue("")
  expect(screen.getByText("旧版合并经历")).toBeInTheDocument()
  fireEvent.change(screen.getByLabelText("法定姓名"),{target:{value:"演示林"}})
  fireEvent.click(screen.getByRole("button",{name:"新增家庭成员"}))
  const family=within(screen.getByRole("region",{name:"家庭成员"}))
  fireEvent.change(family.getByLabelText("家庭成员关系"),{target:{value:"亲属"}})
  fireEvent.change(family.getByLabelText("姓名"),{target:{value:"演示周"}})
  fireEvent.click(family.getByLabelText("是否紧急联系人"))
  fireEvent.click(screen.getByRole("button",{name:"保存简历"}))
  await waitFor(()=>expect(name).toBe("演示林"))
  expect(sent).toMatchObject({schema_version:2,family_members:[{relationship_code:"亲属",name:"演示周",is_emergency_contact:true}]})
  expect(sent).not.toHaveProperty("contacts")
  expect(sent).not.toHaveProperty("legacy_resume")
  let preview=await screen.findByRole("region",{name:"简历预览"})
  expect(preview).toHaveTextContent("演示林")
  expect(preview).toHaveTextContent("是否紧急联系人是")
  expect(preview).toHaveTextContent("136****1111")
  expect(screen.queryByLabelText("法定姓名")).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole("button",{name:"编辑简历"}))
  fireEvent.change(screen.getByLabelText("法定姓名"),{target:{value:"未保存姓名"}})
  fireEvent.click(screen.getByRole("button",{name:"取消编辑"}))
  preview=await screen.findByRole("region",{name:"简历预览"})
  expect(preview).not.toHaveTextContent("未保存姓名")
  fireEvent.click(within(screen.getByRole("dialog",{name:"我的简历"})).getByRole("button",{name:/close|关闭/i}))
  await waitFor(()=>expect(screen.queryByRole("dialog",{name:"我的简历"})).not.toBeInTheDocument())
  fireEvent.click(screen.getByRole("button",{name:/我的简历/}))
  expect(await screen.findByRole("region",{name:"简历预览"})).toHaveTextContent("演示林")
})
it("仅有 PDF 时先预览，正文保存失败则保留输入",async()=>{
  vi.stubGlobal("fetch",vi.fn(async(_url:string,init:RequestInit)=>init.method==="PUT"
    ?Response.json({message:"未能保存"},{status:409})
    :Response.json({display_name:"演示用户",phone:"136****1111",resume:null,has_file:true,has_avatar:false})))
  render(<CandidateProfile token="candidate" onExpired={()=>undefined} onApplications={()=>undefined}/>)
  fireEvent.click(await screen.findByRole("button",{name:/我的简历/}))
  expect(await within(screen.getByRole("dialog",{name:"我的简历"})).findByRole("region",{name:"简历附件"})).toBeInTheDocument()
  expect(screen.queryByRole("button",{name:"更换附件"})).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole("button",{name:"编辑简历"}))
  fireEvent.change(screen.getByLabelText("法定姓名"),{target:{value:"待保存"}})
  fireEvent.click(screen.getByRole("button",{name:"保存简历"}))
  expect(await screen.findByText("未能保存")).toBeInTheDocument()
  expect(screen.getByLabelText("法定姓名")).toHaveValue("待保存")
})
it("桌面简历和附件位于同一卡片，不重复应聘和退出入口",async()=>{
  vi.stubGlobal("fetch",vi.fn(async(url:string)=>Response.json(url.endsWith("resume-files")?{items:[]}:{display_name:"布局验收",phone:"000****0001",resume:null,has_avatar:false})))
  render(<CandidateProfile token="test" onExpired={()=>undefined} onApplications={()=>undefined} desktop/>)
  await screen.findByText("布局验收")
  const card=within(screen.getByRole("region",{name:"我的简历"}))
  expect(card.getByRole("button",{name:/填写在线简历/})).toBeEnabled()
  expect(card.getByRole("button",{name:/点击上传简历/})).toBeEnabled()
  expect(screen.queryByRole("button",{name:/我的应聘记录|退出登录/})).not.toBeInTheDocument()
})
it("档案异常时显示错误且不提供独立退出按钮",async()=>{
  vi.stubGlobal("fetch",vi.fn(async()=>Response.json({message:"加载失败"},{status:503})))
  render(<CandidateProfile token="candidate" onExpired={()=>undefined} onApplications={()=>undefined}/>)
  expect(await screen.findByText("加载失败")).toBeInTheDocument()
  expect(screen.queryByRole("button",{name:"退出登录"})).not.toBeInTheDocument()
})

it("多段工作经历保留顺序、起止时间和职务描述",async()=>{
  let saved:Record<string,unknown>|undefined
  vi.stubGlobal("fetch",vi.fn(async(_url:string,init:RequestInit)=>{
    if(init.method==="PUT"){saved=JSON.parse(String(init.body));return new Response(null,{status:204})}
    return Response.json({display_name:"演示",phone:"136****1111",resume:null,has_avatar:false,has_file:false})
  }))
  render(<CandidateProfile token="candidate" onExpired={()=>undefined} onApplications={()=>undefined}/>)
  fireEvent.click(await screen.findByRole("button",{name:/我的简历/}))
  fireEvent.change(await screen.findByLabelText("法定姓名"),{target:{value:"演示姓名"}})
  const group=within(screen.getByRole("region",{name:"工作经历"}))
  for(const [i,year] of ["2020","2022"].entries()){
    fireEvent.click(group.getByRole("button",{name:"新增工作经历"}))
    for(const [label,value] of [["公司名称","公司"+i],["职务","专员"+i],["职务描述","描述"+i],["开始日期",year+"-01-01"]]){
      fireEvent.change(group.getAllByLabelText(label)[i],{target:{value}})
    }
  }
  fireEvent.change(group.getAllByLabelText("结束日期（至今留空）")[0],{target:{value:"2019-06-01"}})
  fireEvent.click(screen.getByRole("button",{name:"保存简历"}))
  expect(await screen.findByText("结束日期不能早于开始日期")).toBeInTheDocument()
  expect(saved).toBeUndefined()
  fireEvent.change(group.getAllByLabelText("结束日期（至今留空）")[0],{target:{value:"2021-06-01"}})
  fireEvent.click(screen.getByRole("button",{name:"保存简历"}))
  await waitFor(()=>expect(saved).toMatchObject({work_experiences:[
    {employer_name:"公司0",job_title:"专员0",job_description:"描述0",work_start_date:"2020-01-01",work_end_date:"2021-06-01"},
    {employer_name:"公司1",job_title:"专员1",job_description:"描述1",work_start_date:"2022-01-01"},
  ]}))
})
