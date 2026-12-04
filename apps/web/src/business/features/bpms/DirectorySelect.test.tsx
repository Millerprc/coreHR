// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { fireEvent, render, screen } from "@testing-library/react"
import { expect, it, vi } from "vitest"
import { DirectorySelect } from "./DirectorySelect"

vi.mock("../../client",()=>({apiRequest:vi.fn().mockResolvedValue({items:[]})}))
vi.mock("antd",()=>({
  Alert:()=>null, Input:()=>null, Space:({children}:{children:React.ReactNode})=><div>{children}</div>,
  Select:({allowClear,onChange}:{allowClear:boolean;onChange:(value:undefined)=>void})=><button disabled={!allowClear} onClick={()=>onChange(undefined)}>清空</button>,
}))
it("clears an optional single relation without retaining its old ID",()=>{
  const onChange=vi.fn()
  render(<DirectorySelect token="test" kind="employment" value="old-id" onChange={onChange}/>)
  fireEvent.click(screen.getByRole("button",{name:"清空"}))
  expect(onChange).toHaveBeenCalledWith("")
})
it("keeps the multiple selection contract on clear",()=>{
  const onChange=vi.fn()
  render(<DirectorySelect token="test" kind="user" multiple value={["old-id"]} onChange={onChange}/>)
  fireEvent.click(screen.getByRole("button",{name:"清空"}))
  expect(onChange).toHaveBeenCalledWith([])
})
