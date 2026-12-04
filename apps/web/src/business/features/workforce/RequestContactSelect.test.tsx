// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { useState } from "react"
import { expect, it, vi } from "vitest"
import { RequestContactSelect } from "./RequestContactSelect"
import { atsRequestApi } from "./atsRequestApi"

it("只搜索开启的花名册字段，第四人不能选；删除后可以改选", async()=>{
  const persons=[1,2,3,4].map(n=>({id:String(n),name:`员工${n}`,employee_number:`00000${n}`}))
  const search=vi.spyOn(atsRequestApi,"contacts").mockResolvedValue({items:persons})
  const changed=vi.fn()
  function Example(){
    const [ids,setIds]=useState(["1","2","3"])
    return <RequestContactSelect token="test" label="HRG" initial={persons.slice(0,3)} value={ids}
      onChange={next=>{changed(next);setIds(next)}}/>
  }
  try {
    render(<Example/>)
    expect(search).not.toHaveBeenCalled()
    const input=screen.getByRole("combobox",{name:"HRG"})
    fireEvent.mouseDown(input)
    const fourth=await screen.findByText("员工4（000004）")
    fireEvent.click(fourth)
    expect(changed).not.toHaveBeenCalled()
    fireEvent.keyDown(input,{key:"Backspace",keyCode:8,which:8})
    await waitFor(()=>expect(changed).toHaveBeenCalledWith(["1","2"]))
    fireEvent.click(fourth)
    expect(changed).toHaveBeenLastCalledWith(["1","2","4"])
  } finally {search.mockRestore()}
})
