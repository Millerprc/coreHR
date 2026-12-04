// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { fireEvent, render, screen } from "@testing-library/react"
import { expect, it, vi } from "vitest"
import { PeriodFreezePanel } from "./PeriodFreezePanel"

it("上海新年凌晨创建月结冻结，默认新年一月", async () => {
  vi.useFakeTimers({toFake:["Date"]})
  vi.setSystemTime(new Date("2026-12-31T16:01:00Z"))
  vi.stubGlobal("fetch", vi.fn(async () => Response.json({items:[], total:0})))
  try {
    render(<PeriodFreezePanel token="synthetic" canAdmin />)
    fireEvent.click(screen.getByRole("button",{name:"新增冻结"}))
    expect(await screen.findByLabelText("冻结月份")).toHaveValue("2027-01")
  } finally { vi.useRealTimers(); vi.unstubAllGlobals() }
})
