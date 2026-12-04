// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// BPMS-20261201: editor emits the same scalar types as the backend contract.
import { fireEvent, render, screen } from "@testing-library/react"
import { expect, it, vi } from "vitest"
import { ConditionEditor } from "./ConditionEditor"
import { newField } from "./designer"

it("creates boolean conditions with a boolean comparison value",()=>{
  const onChange=vi.fn()
  render(<ConditionEditor value={null} fields={[{...newField("switch"),key:"flag"}]} onChange={onChange}/>)
  fireEvent.click(screen.getByRole("switch"))
  expect(onChange).toHaveBeenCalledWith({mode:"all",rules:[{field:"flag",operator:"eq",value:false}]})
})

it("emits booleans from the comparison switch",()=>{
  const onChange=vi.fn()
  render(<ConditionEditor value={{mode:"all",rules:[{field:"flag",operator:"eq",value:false}]}} fields={[{...newField("switch"),key:"flag"}]} onChange={onChange}/>)
  fireEvent.click(screen.getByRole("switch",{name:"比较值"}))
  expect(onChange).toHaveBeenLastCalledWith({mode:"all",rules:[{field:"flag",operator:"eq",value:true}]})
})
