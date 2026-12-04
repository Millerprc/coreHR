// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { CampusBatchManager } from "./CampusBatchManager"
import { RecruitmentHomeContent } from "./RecruitmentHomeContent"
import { campusVisibility, type CampusBatch } from "./campusBatches"
import type { RecruitmentRequest } from "./types"

const batch:CampusBatch={code:"SPRING",name:"春季实习批次",season:"spring",employment_type:"intern",valid_from:"2027-03-01",valid_to:"2027-03-31",is_active:true,status:"active",etag:"original"}
const job={recruitment_type_code:"CAMPUS",campus_batch_code:"SPRING",status:"published",valid_from:"2027-03-01",valid_to:"2027-03-31"} as RecruitmentRequest
afterEach(()=>vi.unstubAllGlobals())
describe("校招批次与首页运营",()=>{
  it("批次收窄或到期时仍保留已发布状态，并显示准确的投递窗口",()=>{
    expect(campusVisibility(job,[batch],"2027-03-31")).toBe("在有效期内")
    expect(campusVisibility(job,[{...batch,status:"expired"}],"2027-04-01")).toBe("不可投递：批次已到期")
    expect(campusVisibility({...job,valid_to:"2027-03-29"},[batch],"2027-03-30")).toBe("不可投递：职位已到期")
    expect(campusVisibility(job,[])).toBe("不可投递：批次未配置")
  })
  it("编辑现有批次时保留编号；不接受倒置的有效期",async()=>{
    const writes:{path:string;body:unknown}[]=[]
    vi.stubGlobal("fetch",vi.fn(async(url:RequestInfo|URL,init?:RequestInit)=>{
      if(init?.method==="PUT")writes.push({path:String(url),body:JSON.parse(String(init.body))})
      return Response.json({items:[batch]})
    }))
    render(<CampusBatchManager token="test"/>)
    fireEvent.click(await screen.findByRole("button",{name:/编\s*辑/}))
    const d=within(await screen.findByRole("dialog"))
    expect(d.getByLabelText("批次编号")).toBeDisabled()
    fireEvent.change(d.getByLabelText("结束日期"),{target:{value:"2027-02-01"}})
    fireEvent.click(d.getByRole("button",{name:/保\s*存/}))
    expect(await d.findByText("结束日期不得早于开始日期")).toBeInTheDocument()
    expect(writes).toHaveLength(0)
    fireEvent.change(d.getByLabelText("结束日期"),{target:{value:"2027-03-07"}})
    fireEvent.click(d.getByRole("button",{name:/保\s*存/}))
    await waitFor(()=>expect(writes).toHaveLength(1))
    expect(writes[0]).toMatchObject({path:"/api/v1/ats/campus-batches/SPRING",body:{season:"spring",valid_to:"2027-03-07",expected_etag:"original"}})
    expect(writes[0].body).not.toHaveProperty("code")
  })
  it("运营内容可预览，已发布内容不能直接编辑；下线携带版本",async()=>{
    const record={id:"c1",revision:2,status:"published",kind:"faq",scope:"all",title:"如何投递？",body:"打开职位详情即可投递。",sort_order:0,pinned:false}
    const writes:string[]=[]
    vi.stubGlobal("fetch",vi.fn(async(url:RequestInfo|URL,init?:RequestInit)=>{
      if(init?.method==="POST")writes.push(String(url))
      return Response.json(String(url).includes("?offset=")?{items:[record],total:1}:record)
    }))
    render(<RecruitmentHomeContent token="test"/>)
    await screen.findByText("如何投递？")
    expect(screen.queryByRole("button",{name:/编\s*辑/})).toBeNull()
    fireEvent.click(screen.getByRole("button",{name:/预\s*览/}))
    const d=within(await screen.findByRole("dialog"))
    expect(d.getByText("打开职位详情即可投递。")).toBeInTheDocument()
    fireEvent.click(d.getByRole("button",{name:/close|关\s*闭/i}))
    fireEvent.click(screen.getByRole("button",{name:/下\s*线/}))
    fireEvent.click(await screen.findByRole("button",{name:/OK|确\s*定/}))
    await waitFor(()=>expect(writes).toEqual(["/api/v1/ats/home-content/c1/offline?revision=2"]))
  })
  it("新建指定批次 FAQ 先保存草稿，不会自动发布",async()=>{
    const writes:{path:string;body:unknown}[]=[]
    vi.stubGlobal("fetch",vi.fn(async(url:RequestInfo|URL,init?:RequestInit)=>{
      if(init?.method==="POST")writes.push({path:String(url),body:JSON.parse(String(init.body))})
      return Response.json(String(url).endsWith("/campus-batches")?{items:[batch]}:{items:[],total:0})
    }))
    render(<RecruitmentHomeContent token="test"/>)
    fireEvent.click(screen.getByRole("button",{name:"新建运营内容"}))
    const d=within(await screen.findByRole("dialog"))
    for(const [field,option] of [["栏目","常见问题"],["投放范围","指定校招批次"],["校招批次","春季实习批次 (SPRING)"]]){
      fireEvent.mouseDown(await d.findByLabelText(field))
      fireEvent.click(await screen.findByText(option,{selector:".ant-select-item-option-content"}))
    }
    fireEvent.change(d.getByLabelText("问题"),{target:{value:"如何投递？"}})
    fireEvent.change(d.getByLabelText("答案"),{target:{value:"打开职位详情。"}})
    fireEvent.click(d.getByRole("button",{name:"保存草稿"}))
    await waitFor(()=>expect(writes).toHaveLength(1))
    expect(writes[0]).toMatchObject({path:"/api/v1/ats/home-content",body:{kind:"faq",scope:"batch",campus_batch_code:"SPRING",title:"如何投递？",body:"打开职位详情。",desktop_image:null}})
  })
  it("Banner 图片在本地读取后预览；桌面端必填，移动端可省略",async()=>{
    const writes:Record<string,unknown>[]=[]
    vi.stubGlobal("fetch",vi.fn(async(_url:RequestInfo|URL,init?:RequestInit)=>{
      if(init?.method==="POST")writes.push(JSON.parse(String(init.body)))
      return Response.json({items:[],total:0})
    }))
    render(<RecruitmentHomeContent token="test"/>)
    fireEvent.click(screen.getByRole("button",{name:"新建运营内容"}))
    const d=within(await screen.findByRole("dialog"))
    fireEvent.change(d.getByLabelText("标题"),{target:{value:"春招进行中"}})
    fireEvent.click(d.getByRole("button",{name:"保存草稿"}))
    await d.findByText("请填写此项")
    expect(writes).toHaveLength(0)
    const desktop=d.getByLabelText("桌面端图片")
    fireEvent.change(desktop,{target:{files:[new File(["bad"],"bad.svg",{type:"image/svg+xml"})]}})
    expect(await d.findByText(/请选择不超过 256 KiB/)).toBeInTheDocument()
    fireEvent.change(desktop,{target:{files:[new File(["test-pixels"],"demo.png",{type:"image/png"})]}})
    expect(await d.findByRole("img",{name:"当前配图预览"})).toHaveAttribute("src","data:image/png;base64,dGVzdC1waXhlbHM=")
    fireEvent.click(d.getByRole("button",{name:"保存草稿"}))
    await waitFor(()=>expect(writes).toHaveLength(1))
    expect(writes[0]).toMatchObject({desktop_image:"data:image/png;base64,dGVzdC1waXhlbHM=",mobile_image:null})
  })
})
