// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { RecruitmentWorkspace } from "./RecruitmentWorkspace"


describe("RecruitmentWorkspace", () => {
  beforeEach(() => vi.restoreAllMocks())

  const draft = {
    id:"r1",request_number:"REQ-100",recruitment_type_code:"SOCIAL",job_id:"job",organization_id:"org",
    requested_count:2,status:"draft",position_title:"研发经理",reason:"扩招",jd:"带领研发团队",valid_from:"2026-01-01",
    valid_to:"2028-12-01",target_month:"2026-12-01",salary_min:"12000",salary_max:"20000",currency:"CNY",salary_period:"month",
    leader_person_ids:["former"],leader_persons:[{id:"former",name:"历史负责人",employee_number:"000301"}],
    hrg_person_ids:[],hrg_persons:[],
  }
  function atsMock(status:string, withTemplate=false, pending=false) {
    const writes:{path:string;body:Record<string,unknown>}[]=[]
    vi.stubGlobal("fetch",vi.fn(async(input:RequestInfo|URL,init?:RequestInit)=>{
      const path=String(input)
      if(init?.method && init.method!=="GET"){
        writes.push({path,body:JSON.parse(String(init.body || "{}"))})
        return Response.json({})
      }
      if(path.endsWith("/approval-version")) return Response.json({
        id:"original",version:2,definition:{name:"原招聘流程",groups:[],fields:[
          {key:"note",label:"审批备注",type:"text"},{key:"target_month",label:"审批月份",type:"text"},
          {key:"campus_batch_code",label:"审批批次",type:"text"}]},
      })
      if(path.includes("/bpms/versions")) return Response.json({items:withTemplate?[{
        id:"tpl",version:1,status:"published",definition:{name:"招聘自定义",adapter:"recruitment_request",groups:[],nodes:[],edges:[],fields:[
          {key:"reason",label:"需求原因",type:"text"},
          {key:"additional",label:"补充说明",type:"text"}]},
      }]:[]})
      if(path.endsWith("/campus-batches")) return Response.json({items:[
        {code:"SPRING",name:"春季校招",is_active:true,status:"upcoming",valid_from:"2027-02-01",valid_to:"2027-05-31"},
        {code:"OLD",name:"停用批次",is_active:false,status:"disabled"}]})
      if(path.includes("/WORK_LOCATION/")) return Response.json({items:[{code:"SHANGHAI",name:"上海",is_active:true},{code:"BEIJING",name:"北京",is_active:true}]})
      if(path.includes("/dictionaries/")) return Response.json({items:[
        {code:"SOCIAL",name:"社招",is_active:true},{code:"CAMPUS",name:"校招",is_active:true}]})
      if(path.includes("/ats-options/organizations")) return Response.json({items:[{id:"org",name:"产品部",code:"ORG"}],total:1})
      if(path.includes("/ats-options/jobs")) return Response.json({items:[{id:"job",name:"研发经理",code:"RESEARCH"}],total:1})
      if(path.includes("/ats-options/persons")) return Response.json({items:[{id:"p4",name:"合成伙伴",employee_number:"000004"}]})
      if(path.includes("/recruitment-requests"))return Response.json({items:[{...draft,status,revision:3,pending_change_submission_id:pending?"sub":null}],total:1})
      return Response.json({}, {status:404})
    }))
    return writes
  }
  it("从发布详情直接修改，无需变更原因；按原单位保存薪酬",async()=>{
    const writes=atsMock("published")
    render(<RecruitmentWorkspace token="test" canAdmin/>)
    fireEvent.click(await screen.findByRole("button",{name:/详\s*情/}))
    const detail=within((await screen.findByText("招聘需求详情")).closest<HTMLElement>('[role="dialog"]')!)
    expect(detail.getByText("12–20K / 月")).toBeInTheDocument()
    expect(detail.getByText("历史负责人（000301）")).toBeInTheDocument()
    fireEvent.click(detail.getByRole("button",{name:/修\s*改/}))
    const form=within((await screen.findByText("修改已发布招聘需求")).closest<HTMLElement>('[role="dialog"]')!)
    expect(form.queryByLabelText("变更原因")).toBeNull()
    expect(form.getByLabelText("薪酬下限（K）")).toHaveDisplayValue("12")
    const hrg=form.getByRole("combobox",{name:"HRG"})
    fireEvent.mouseDown(hrg)
    fireEvent.change(hrg,{target:{value:"000004"}})
    fireEvent.click(await screen.findByText("合成伙伴（000004）"))
    fireEvent.keyDown(hrg,{key:"Escape",keyCode:27})
    fireEvent.change(form.getByLabelText("有效期开始"),{target:{value:"2026-12-01"}})
    await waitFor(()=>expect(vi.mocked(fetch).mock.calls.some(([url])=>String(url).includes("ats-options/jobs?")&&String(url).includes("effective_at=2026-12-01"))).toBe(true))
    const save=form.getByRole("button",{name:"保存修改"})
    await waitFor(()=>expect(save).toBeEnabled());fireEvent.click(save)
    await waitFor(()=>expect(writes[0]).toMatchObject({path:"/api/v1/lifecycle/ats-recruitment-requests/r1?expected_revision=3",body:{valid_from:"2026-12-01",salary_min:"12000",leader_person_ids:["former"],hrg_person_ids:["p4"]}}))
  })
  it("变更必须写原因，使用原流程提交拟议值而非直接保存",async()=>{
    const writes=atsMock("published")
    render(<RecruitmentWorkspace token="test" canAdmin/>)
    fireEvent.click(await screen.findByRole("button",{name:/详\s*情/}))
    fireEvent.click(await screen.findByRole("button",{name:/变\s*更/}))
    const form=within((await screen.findByText("变更已发布招聘需求")).closest<HTMLElement>('[role="dialog"]')!)
    fireEvent.change(form.getByLabelText("职位展示名称"),{target:{value:"高级研发经理"}})
    fireEvent.change(form.getByLabelText("薪酬下限（K）"),{target:{value:"8.12501"}})
    const save=form.getByRole("button",{name:"提交变更审批"})
    await waitFor(()=>expect(save).toBeEnabled());fireEvent.click(save)
    expect(await form.findByText("请填写变更原因")).toBeInTheDocument()
    expect(writes).toHaveLength(0)
    expect(form.getByDisplayValue("2026-12-01")).toBeDisabled()
    const remarks=form.getAllByRole("textbox").find(el=>el.closest(".ant-form-item")?.textContent?.includes("审批备注"))!
    fireEvent.change(remarks,{target:{value:"复核"}})
    fireEvent.change(form.getByLabelText("变更原因"),{target:{value:"调整职称"}})
    fireEvent.click(save)
    await waitFor(()=>expect(writes[0]).toMatchObject({path:"/api/v1/bpms/recruitment-requests/r1/changes",body:{
      proposed:{position_title:"高级研发经理",target_month:"2026-12-01",salary_min:"8125.01",leader_person_ids:["former"],hrg_person_ids:[]},version_id:"original",expected_revision:3,change_reason:"调整职称",
    }}))
    expect(writes[0].body.values).toEqual({note:"复核"})
  })
  it("变更在审时保留已发布详情，不能重复修改或提交",async()=>{
    atsMock("published",true,true)
    render(<RecruitmentWorkspace token="test" canAdmin/>)
    fireEvent.click(await screen.findByRole("button",{name:/详\s*情/}))
    const detail=within(await screen.findByRole("dialog"))
    expect(detail.getByText("变更审批中，当前发布内容保持不变。")).toBeInTheDocument()
    expect(detail.queryByRole("button",{name:/修\s*改|变\s*更/})).toBeNull()
  })
  it("无已发布模板不允许将新需求直接标为已提交", async()=>{
    const writes=atsMock("draft")
    render(<RecruitmentWorkspace token="test" canAdmin/>)
    fireEvent.click(await screen.findByRole("button",{name:"提交审批"}))
    const dialog=await screen.findByRole("dialog")
    expect(await within(dialog).findByText("尚无已发布的招聘需求审批模板")).toBeInTheDocument()
    expect(within(dialog).getByRole("button",{name:"提交审批"})).toBeDisabled()
    expect(writes).toHaveLength(0)
  })
  it("校招引用启用的批次，切换社招后不展示校招批次",async()=>{
    atsMock("draft")
    render(<RecruitmentWorkspace token="test" canAdmin/>)
    fireEvent.click(screen.getByRole("button",{name:"新建招聘需求"}))
    const dialog=within(await screen.findByRole("dialog"))
    fireEvent.mouseDown(dialog.getByLabelText("招聘类型"))
    fireEvent.click(await screen.findByText("校招",{selector:".ant-select-item-option-content"}))
    fireEvent.mouseDown(await dialog.findByLabelText("校招批次"))
    fireEvent.click(await screen.findByText("春季校招",{selector:".ant-select-item-option-content"}))
    expect(screen.queryByText("停用批次")).toBeNull()
    expect(await dialog.findByText(/批次有效期：2027-02-01 至 2027-05-31/)).toBeInTheDocument()
    fireEvent.mouseDown(dialog.getByLabelText("招聘类型"))
    fireEvent.click(await screen.findByText("社招",{selector:".ant-select-item-option-content"}))
    await waitFor(()=>expect(dialog.queryByLabelText("校招批次")).toBeNull())
  })
  it("退回可重提，专用审批入口仅提交自定义值", async()=>{
    const writes=atsMock("rejected",true)
    render(<RecruitmentWorkspace token="test" canAdmin/>)
    fireEvent.click(await screen.findByRole("button",{name:"提交审批"}))
    const dialog=await screen.findByRole("dialog")
    const reason=await within(dialog).findByDisplayValue("扩招")
    expect(reason).toBeDisabled()
    const custom=within(dialog).getAllByRole("textbox").find(el=>!el.hasAttribute("disabled"))!
    fireEvent.change(custom,{target:{value:"关键岗位"}})
    fireEvent.click(within(dialog).getByRole("button",{name:"提交审批"}))
    await waitFor(()=>expect(writes[0]).toMatchObject({path:"/api/v1/bpms/recruitment-requests/r1/submit",body:{version_id:"tpl",values:{additional:"关键岗位"}}}))
    expect(writes[0].body.values).toEqual({additional:"关键岗位"})
    expect(writes[0].body.idempotency_key).toBeTruthy()
  })
  it("审批通过后仍需手动确认，方会发布职位",async()=>{
    const writes=atsMock("approved")
    render(<RecruitmentWorkspace token="test" canAdmin/>)
    const publish=await screen.findByRole("button",{name:"发布职位"})
    expect(writes).toHaveLength(0)
    fireEvent.click(publish)
    fireEvent.click(await screen.findByRole("button",{name:/OK|确\s*定/}))
    await waitFor(()=>expect(writes[0].path).toBe("/api/v1/lifecycle/ats-recruitment-requests/r1/publish"))
  })
  it("退回可修改原单而非创建新需求",async()=>{
    const writes=atsMock("rejected")
    render(<RecruitmentWorkspace token="test" canAdmin/>)
    fireEvent.click(await screen.findByRole("button",{name:/编\s*辑/}))
    const dialog=await screen.findByRole("dialog")
    fireEvent.change(within(dialog).getByLabelText("职位展示名称"),{target:{value:"高级研发经理"}})
    await waitFor(()=>expect(within(dialog).getByRole("button",{name:"保存草稿"})).toBeEnabled())
    fireEvent.click(within(dialog).getByRole("button",{name:"保存草稿"}))
    await waitFor(()=>expect(writes[0]).toMatchObject({path:"/api/v1/lifecycle/ats-recruitment-requests/r1",body:{position_title:"高级研发经理",requested_count:2,job_id:"job",organization_id:"org"}}))
    expect(writes[0].body.status).toBeUndefined()
  })
  it("新单用部门、职位和启用类型保存草稿，不自动提交或发布",async()=>{
    const writes=atsMock("draft")
    render(<RecruitmentWorkspace token="test" canAdmin/>)
    fireEvent.click(screen.getByRole("button",{name:"新建招聘需求"}))
    const dialog=await screen.findByRole("dialog")
    for(const [label,option] of [["部门","产品部 (ORG)"],["职位","研发经理 (RESEARCH)"],["招聘类型","社招"]]){
      fireEvent.mouseDown(within(dialog).getByLabelText(label))
      fireEvent.click(await screen.findByText(option,{selector:".ant-select-item-option-content"}))
    }
    fireEvent.mouseDown(within(dialog).getByLabelText("工作地"))
    for(const city of ["北京","上海"])fireEvent.click(await screen.findByText(city,{selector:".ant-select-item-option-content"}))
    for(const [label,value] of [["有效期开始","2026-12-01"],["有效期结束","2026-12-30"],["职位描述（JD）","开发"],["需求原因","项目增员"],["薪酬下限（K）","10"],["薪酬上限（K）","18.5"]]){
      const input=within(dialog).getByLabelText(label)
      fireEvent.change(input,{target:{value}});fireEvent.blur(input)
    }
    fireEvent.click(within(dialog).getByRole("button",{name:"保存草稿"}))
    await waitFor(()=>expect(writes).toHaveLength(1))
    expect(writes[0]).toMatchObject({path:"/api/v1/lifecycle/ats-recruitment-requests",body:{
      organization_id:"org",job_id:"job",recruitment_type_code:"SOCIAL",position_title:"研发经理",requested_count:1,
      work_location_codes:["BEIJING","SHANGHAI"],
      valid_from:"2026-12-01",valid_to:"2026-12-30",currency:"CNY",salary_period:"month",salary_min:"10000",salary_max:"18500",
    }})
  })

  it("招聘开始日变化时使用新时点的岗位，迟到的上一个时点结果被丢弃",async()=>{
    atsMock("draft")
    const fallback=fetch
    let resolveOld!: (value:Response)=>void
    const futureA="2030-11-01",futureB="2031-11-01"
    vi.stubGlobal("fetch",vi.fn(async(input:RequestInfo|URL,init?:RequestInit)=>{
      const url=new URL(String(input),"http://localhost")
      if(url.pathname.endsWith("/ats-options/jobs")){
        if(url.searchParams.get("effective_at")===futureA)return new Promise<Response>(resolve=>{resolveOld=resolve})
        if(url.searchParams.get("effective_at")===futureB)return Response.json({items:[{id:"b",name:"未来职位",code:"FUTURE"}],total:1})
      }
      return fallback(input,init)
    }))
    render(<RecruitmentWorkspace token="test" canAdmin/>)
    fireEvent.click(screen.getByRole("button",{name:"新建招聘需求"}))
    const dialog=await screen.findByRole("dialog"),start=within(dialog).getByLabelText("有效期开始")
    fireEvent.change(start,{target:{value:futureA}})
    await waitFor(()=>expect(resolveOld).toBeTypeOf("function"))
    expect(within(dialog).getByRole("button",{name:"保存草稿"})).toBeDisabled()
    fireEvent.change(start,{target:{value:futureB}})
    await waitFor(()=>expect(within(dialog).getByRole("button",{name:"保存草稿"})).toBeEnabled())
    await act(async()=>resolveOld(Response.json({items:[{id:"a",name:"过时结果",code:"OLD"}],total:1})))
    fireEvent.mouseDown(within(dialog).getByLabelText("职位"))
    expect(await screen.findByText("未来职位 (FUTURE)")).toBeInTheDocument()
    expect(screen.queryByText("过时结果 (OLD)")).toBeNull()
  })
  it("keeps recruitment usable when no matching headcount plan exists", async () => {
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const path = String(input)
      if (path.includes("/ats-options/organizations")) return Response.json({items:[{ id: "org-1", code: "730001", name: "合成组织" }],total:1})
      if (path.includes("/ats-options/jobs")) return Response.json({ items: [{ id: "job-1", code: "JOB-1", name: "合成职务" }], total: 1, limit: 200, offset: 0 })
      if (path.includes("/lifecycle/recruitment-requests")) return Response.json({ items: [{
        id: "request-1",
        request_number: "R00000001",
        organization_id: "org-1",
        job_id: "job-1",
        requested_count: 2,
        target_month: "2026-08-01",
        status: "draft",
        reason: "合成招聘需求",
        workflow_instance_id: null,
      }], total: 1, limit: 200, offset: 0 })
      if (path.endsWith("/ats-recruitment-requests/request-1/headcount-reference")) return Response.json({ period_month: "2026-08-01", as_of: "2026-08-09", items: [] })
      return Response.json({}, { status: 404 })
    }))

    render(<RecruitmentWorkspace token="synthetic-token" canAdmin />)

    expect(await screen.findByText("R00000001")).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "查看编制" }))

    expect(await screen.findByText("相同组织、职务和月份暂无编制记录；仍可继续招聘")).toBeInTheDocument()
    expect(screen.getByText("参考信息不会阻断招聘")).toBeInTheDocument()
  })
})
