// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { CareersApp } from "./CareersApp"
import { sessionKey } from "./portalApi"

const job={id:"job-1",position_title:"研发工程师",department:"平台部",recruitment_type_code:"SOCIAL",salary_min:"12000",salary_max:"19000",currency:"CNY",salary_period:"month",valid_to:"2026-12-31",jd:"参与平台研发"}
function setup(options:{busy?:boolean;retry?:boolean;expired?:boolean;noResume?:boolean;onlineOnly?:boolean}={}){
  let applied=false,withdrawn=false,read=false
  const attempts:Record<string,unknown>[]=[]
  const mock=vi.fn(async(input:RequestInfo|URL,init?:RequestInit)=>{
    const url=new URL(String(input),"http://localhost")
    const headers=new Headers(init?.headers)
    expect(url.pathname.startsWith("/api/v1/ats/portal/")).toBe(true)
    if(url.pathname.endsWith("/login")){
      expect(headers.has("Authorization")).toBe(false)
      expect(JSON.parse(String(init?.body))).toMatchObject({phone:"13600001111",code:"000000"})
      return Response.json({token:"candidate-1",expires_at:"2026-12-03T00:00:00Z"})
    }
    if(!headers.has("Authorization"))expect(url.pathname.split("/").pop()).toMatch(/^(jobs|home-content|campus-batches|discovery)$/)
    else expect(headers.get("Authorization")).toBe("Bearer candidate-1")
    if(url.pathname.endsWith("/discovery"))return Response.json({open_jobs:2,new_this_month:1,cities:1,categories:[],locations:[{code:"SH",name:"上海"}],teams:[{name:"研发部",open_jobs:2}]})
    if(url.pathname.endsWith("/logout"))return new Response(null,{status:204})
    if(options.expired)return Response.json({message:"过期"},{status:401})
    if(url.pathname.endsWith("/profile"))return Response.json({display_name:"演示候选人",phone:"136****1111",resume:null,has_avatar:false,has_file:false})
    if(url.pathname.endsWith("/resume-options"))return Response.json({items:options.noResume?[]:[
      ...options.onlineOnly?[]:[{id:"file-a",name:"研发简历.pdf",is_default:true}],
      {id:"online",name:"在线简历",is_default:!!options.onlineOnly},
    ]})
    if(url.pathname.endsWith("/messages/read-all")||url.pathname.endsWith("/messages/m1/read")){read=true;return new Response(null,{status:204})}
    if(url.pathname.endsWith("/messages"))return Response.json({items:[{id:"m1",title:"面试邀请",position_title:"研发工程师",body:"简历评估中 → 安排面试",read_at:read?"2026-12-03":null,created_at:"2026-12-02T01:00:00Z"}],total:1,unread_count:read?0:1})
    if(url.pathname.endsWith("/campus-batches"))return Response.json({items:[{code:"X",name:"春季实习生招聘"}]})
    if(url.pathname.endsWith("/home-content")){
      const targeted=url.searchParams.get("channel")==="campus"&&url.searchParams.get("campus_batch_code")==="X"
      return Response.json({items:targeted?[
        {id:"1",kind:"banner",title:"春招见面会",body:"周三开放",link_url:"https://example.org/jobs"},
        {id:"2",kind:"banner",title:"实习体验日"},
        {id:"3",kind:"faq",title:"需要成绩单吗？",body:"投递时无需提交。"},
        {id:"4",kind:"notice",title:"网申须知",body:"请更新简历。"},
      ]:[]})
    }
    if(url.pathname.endsWith("/jobs")){
      const rows=applied?[]:url.searchParams.get("type_code")==="CAMPUS"?[{...job,id:"campus",position_title:"校招工程师",recruitment_type_code:"CAMPUS",campus_batch_name:"春季实习生招聘"}]:[job,{...job,id:"job-2",position_title:"产品经理",recruitment_type_code:"REFERRAL"}]
      return Response.json({items:rows,total:rows.length,interview_busy:options.busy ?? false})
    }
    if(url.pathname.endsWith("/withdraw")){withdrawn=true;return new Response(null,{status:204})}
    if(init?.method==="POST"){
      const body=JSON.parse(String(init.body));attempts.push(body)
      if(options.retry&&attempts.length===1)throw Error("网络异常")
      applied=true
      return Response.json({items:body.request_ids.map((request_id:string)=>({request_id,success:true,message:"投递成功"}))})
    }
    return Response.json({items:[{id:"app-1",request_id:"job-1",position_title:job.position_title,status:withdrawn?"withdrawn":"active",status_label:withdrawn?"已撤回":"已投递",attempt_no:2,paused:!withdrawn,created_at:"2026-12-02T08:00:00Z"}],total:1})
  })
  vi.stubGlobal("fetch",mock)
  return {mock,attempts}
}
describe("ATS 候选人门户",()=>{
  beforeEach(()=>{sessionStorage.clear();vi.unstubAllGlobals()})
  it("桌面保留画板四项导航；登录后从账号菜单进入消息",async()=>{
    const original=window.matchMedia
    vi.stubGlobal("matchMedia",(q:string)=>({...original(q),matches:q==="(min-width: 761px)"}))
    sessionStorage.setItem(sessionKey,"candidate-1")
    setup();render(<CareersApp/>)
    expect(screen.getAllByText("开放职位").length).toBeGreaterThan(0)
    expect(screen.getByText("覆盖城市")).toBeVisible()
    expect(screen.queryByText("在职员工")).not.toBeInTheDocument()
    expect(screen.queryByText("员工留存")).not.toBeInTheDocument()
    expect(within(screen.getByRole("navigation",{name:"主导航"})).getAllByRole("button").map(b=>b.textContent)).toEqual(["首页","社会招聘","校园招聘","个人中心"])
    fireEvent.click(screen.getByRole("button",{name:"账号菜单"}))
    fireEvent.click(await screen.findByRole("menuitem",{name:/我的消息/}))
    expect(await screen.findByRole("region",{name:"应聘进度站内信"})).toBeVisible()
    expect(await screen.findByText("面试邀请")).toBeVisible()
  })
  it("桌面匿名可搜索、筛城市、浏览校招批次；投递和个人中心仍要求登录",async()=>{
    const original=window.matchMedia
    vi.stubGlobal("matchMedia",(q:string)=>({...original(q),matches:q==="(min-width: 761px)"}))
    const {mock}=setup();render(<CareersApp/>)
    expect(await screen.findByText("研发部")).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText("职位关键词"),{target:{value:"开发"}})
    fireEvent.click(screen.getByRole("button",{name:"搜索职位"}))
    await screen.findByText("研发工程师")
    expect(mock.mock.calls.some(([url])=>String(url).includes("q=%E5%BC%80%E5%8F%91"))).toBe(true)
    const cities=within(screen.getByRole("group",{name:"所在城市"}))
    fireEvent.click(await cities.findByRole("button",{name:"上海"}))
    await waitFor(()=>expect(mock.mock.calls.some(([url])=>String(url).includes("work_location_code=SH"))).toBe(true))
    const nav=within(screen.getByRole("navigation",{name:"主导航"}))
    fireEvent.click(nav.getByRole("button",{name:"校园招聘"}))
    fireEvent.click(await screen.findByRole("button",{name:"进入批次"}))
    await screen.findByRole("button",{name:"校招工程师"})
    expect(mock.mock.calls.some(([url])=>String(url).includes("campus_batch_code=X"))).toBe(true)
    fireEvent.click(screen.getByRole("button",{name:"投递职位"}))
    expect(await screen.findByLabelText("演示手机号")).toBeInTheDocument()
    expect(mock.mock.calls.some(([,init])=>init?.method==="POST")).toBe(false)
  })
  it("HR 会话不能代替候选人；独立演示登录后可看详情，退出不影响 HR",async()=>{
    sessionStorage.setItem("corehr.business.access_token","hr-only")
    const {mock}=setup();render(<CareersApp/>)
    await screen.findByText("研发工程师")
    expect(mock.mock.calls.every(([,init])=>!new Headers(init?.headers).has("Authorization"))).toBe(true)
    fireEvent.click(screen.getByRole("button",{name:/^登\s*录$/}))
    expect(screen.getByText("候选人登录")).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText("演示手机号"),{target:{value:"13600001111"}})
    fireEvent.change(screen.getByLabelText("演示验证码"),{target:{value:"000000"}})
    fireEvent.click(screen.getByRole("button",{name:"验证并登录"}))
    await waitFor(()=>expect(sessionStorage.getItem(sessionKey)).toBe("candidate-1"))
    await waitFor(()=>expect(screen.queryByLabelText("演示手机号")).not.toBeInTheDocument())
    await screen.findByText("研发工程师")
    fireEvent.click(screen.getByLabelText("研发工程师的职位操作"))
    fireEvent.click(screen.getAllByRole("button",{name:"查看详情"})[0])
    const dialog=await screen.findByRole("dialog")
    expect(within(dialog).getByText("参与平台研发")).toBeInTheDocument()
    fireEvent.click(within(dialog).getByRole("button",{name:/close|关闭/i}))
    fireEvent.click(screen.getByRole("button",{name:"我的"}))
    expect(screen.queryByRole("button",{name:"退出登录"})).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole("button",{name:"账号菜单"}))
    expect(sessionStorage.getItem(sessionKey)).toBe("candidate-1")
    fireEvent.click(await screen.findByRole("menuitem",{name:"退出登录"}))
    expect(sessionStorage.getItem(sessionKey)).toBeNull()
    expect(mock.mock.calls.some(([url,init])=>String(url).endsWith("/logout")&&init?.method==="POST")).toBe(true)
    expect(sessionStorage.getItem("corehr.business.access_token")).toBe("hr-only")
  })
  it("批投包含内推时要求工号，网络重试复用同一次投递标识并刷新",async()=>{
    sessionStorage.setItem(sessionKey,"candidate-1")
    const {attempts}=setup({retry:true});render(<CareersApp/>)
    fireEvent.click(await screen.findByLabelText("研发工程师的职位操作"))
    fireEvent.click(await screen.findByLabelText("产品经理的职位操作"))
    fireEvent.click(await screen.findByLabelText("选择研发工程师"));fireEvent.click(screen.getByLabelText("选择产品经理"))
    fireEvent.click(screen.getByRole("button",{name:"批量投递（2）"}))
    const dialog=await screen.findByRole("dialog")
    const submit=within(dialog).getByRole("button",{name:"确认投递"})
    expect(submit).toBeDisabled()
    fireEvent.mouseDown(await within(dialog).findByLabelText("产品经理的投递简历"))
    fireEvent.click(await screen.findByText("在线简历",{selector:".ant-select-item-option-content"}))
    fireEvent.change(within(dialog).getByLabelText("内推员工工号"),{target:{value:"000123"}})
    fireEvent.click(submit);await screen.findByText("网络异常")
    fireEvent.click(submit);await screen.findByText("暂无符合条件的可投职位")
    expect(attempts).toHaveLength(2);expect(attempts[0]).toMatchObject({idempotency_key:expect.any(String),request_ids:["job-1","job-2"],referrer_number:"000123",resume_choices:{"job-1":"file-a","job-2":"online"}})
    expect(attempts[0]).toEqual(attempts[1]);expect(screen.getByText("产品经理：投递成功")).toBeInTheDocument()
  })
  it.each([true,false])("投递时可只使用在线简历；没有材料则引导填写（无材料 %s）",async noResume=>{
    sessionStorage.setItem(sessionKey,"candidate-1")
    const {attempts}=setup({noResume,onlineOnly:true});render(<CareersApp/>)
    fireEvent.click(await screen.findByLabelText("研发工程师的职位操作"))
    fireEvent.click(screen.getAllByRole("button",{name:"投递职位"})[0])
    const dlg=within(await screen.findByRole("dialog"))
    if(noResume){
      await dlg.findByText("还没有可投递的简历")
      expect(dlg.getByRole("button",{name:"确认投递"})).toBeDisabled()
      fireEvent.click(dlg.getByRole("button",{name:"去个人中心"}))
      expect(await screen.findByRole("button",{name:/我的简历/})).toBeVisible()
      expect(attempts).toHaveLength(0)
    }else{
      await dlg.findByLabelText("研发工程师的投递简历")
      fireEvent.click(dlg.getByRole("button",{name:"确认投递"}))
      await waitFor(()=>expect(attempts[0]).toMatchObject({resume_choices:{"job-1":"online"}}))
    }
  })
  it("面试占用停止投递、历史可查并支持确认撤回",async()=>{
    sessionStorage.setItem(sessionKey,"candidate-1");setup({busy:true});render(<CareersApp/>)
    expect(await screen.findByText(/暂不能投递新职位/)).toBeInTheDocument()
    fireEvent.click(screen.getByLabelText("研发工程师的职位操作"))
    screen.getAllByRole("button",{name:"投递职位"}).forEach(b=>expect(b).toBeDisabled())
    fireEvent.click(screen.getByRole("button",{name:"我的"}))
    fireEvent.click(await screen.findByRole("button",{name:/我的应聘记录/}))
    expect(await screen.findByText("面试期间暂停推进")).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button",{name:"撤回投递"}));fireEvent.click(await screen.findByRole("button",{name:"确认撤回"}))
    expect(await screen.findByText("已撤回")).toBeInTheDocument()
    await waitFor(()=>expect(screen.queryByRole("button",{name:"撤回投递"})).toBeNull())
  })
  it("服务端判定候选人会话过期后返回验证页",async()=>{
    sessionStorage.setItem(sessionKey,"candidate-1");setup({expired:true});render(<CareersApp/>)
    expect(await screen.findByText("登录已失效，请重新验证演示账号。")).toBeInTheDocument()
    expect(sessionStorage.getItem(sessionKey)).toBeNull()
  })
  it("招聘频道使用服务端批次，站内信支持已读",async()=>{
    sessionStorage.setItem(sessionKey,"candidate-1");const {mock}=setup();render(<CareersApp/>)
    await screen.findByText("研发工程师")
    fireEvent.click(screen.getByRole("tab",{name:"校招"}))
    expect(await screen.findByRole("heading",{name:"春招见面会"})).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button",{name:"下一个活动"}))
    expect(screen.getByRole("heading",{name:"实习体验日"})).toBeInTheDocument()
    fireEvent.click(screen.getByText("需要成绩单吗？"))
    expect(screen.getByText("投递时无需提交。")).toBeVisible()
    expect(screen.getByText("网申须知")).toBeInTheDocument()
    expect(await screen.findByRole("button",{name:"校招工程师"})).toBeInTheDocument()
    expect(mock.mock.calls.some(([url])=>String(url).includes("type_code=CAMPUS")&&String(url).includes("campus_batch_code=X"))).toBe(true)
    fireEvent.click(screen.getByRole("button",{name:/消息/}))
    await screen.findByText("简历评估中 → 安排面试")
    fireEvent.click(screen.getByRole("button",{name:"全部标为已读"}))
    expect(await screen.findByText("0 条未读")).toBeInTheDocument()
  })
})
