// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach,expect,it,vi } from "vitest"
import { ApplicationSummary } from "./ApplicationSummary"
import { CareersApp } from "./CareersApp"
import { sessionKey } from "./portalApi"

afterEach(()=>{vi.unstubAllGlobals();sessionStorage.clear()})

it("按累计、面试、通过、结束显示真实汇总，不将缺失或加载中的计数显示为零",()=>{
  const {rerender}=render(<ApplicationSummary/>)
  expect(screen.getAllByText("—")).toHaveLength(4)
  rerender(<ApplicationSummary counts={{total:7,interview:2,passed:1,ended:0}}/>)
  for(const [label,value] of [["累计投递","7"],["面试中","2"],["已通过","1"],["已结束","0"]]){
    expect(screen.getByText(label).nextElementSibling).toHaveTextContent(value)
  }
})

it("桌面将概览和投递记录分卡，详情可查看且保留撤回入口",async()=>{
  sessionStorage.setItem(sessionKey,"synthetic")
  const matchMedia=window.matchMedia
  vi.stubGlobal("matchMedia",(q:string)=>({...matchMedia(q),matches:q==="(min-width: 761px)"}))
  vi.stubGlobal("fetch",async(input:RequestInfo|URL)=>{
    const url=new URL(String(input),"http://localhost")
    const urls:Record<string,unknown>={
      profile:{display_name:"测试人",phone:"000****0000"},
      discovery:{open_jobs:0,new_this_month:0,cities:0},
      applications:{items:[{id:"example",position_title:"产品助理",status:"active",status_label:"已投递",created_at:"2026-12-03T00:00:00Z",attempt_no:1}],total:1,counts:{total:1,active:1,interview:0,passed:0,ended:0}}
    }
    return Response.json(urls[url.pathname.split("/").pop()??""]??{items:[],total:0})
  })
  render(<CareersApp/>)
  fireEvent.click(within(screen.getByRole("navigation",{name:"主导航"})).getByRole("button",{name:"个人中心"}))
  await screen.findByRole("heading",{name:"产品助理"})
  const overview=screen.getByRole("region",{name:"应聘概览"})
  expect(within(overview).queryByText("产品助理")).toBeNull()
  const records=screen.getByRole("region",{name:"应聘记录"})
  fireEvent.click(within(records).getByRole("button",{name:"查看详情"}))
  const detail=await screen.findByRole("dialog",{name:"应聘详情"})
  expect(within(detail).getByText("产品助理")).toBeInTheDocument()
  expect(within(detail).getByRole("button",{name:"撤回投递"})).toBeInTheDocument()
})
