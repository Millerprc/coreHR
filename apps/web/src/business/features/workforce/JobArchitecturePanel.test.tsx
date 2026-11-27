// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { render, screen } from "@testing-library/react"
import { expect, it } from "vitest"
import { JobArchitecturePanel } from "./JobArchitecturePanel"
it("routes legacy headcount maintenance to the canonical pages", () => {
  render(<JobArchitecturePanel token="test" canAdmin />)
  expect(screen.getByRole("link", { name: "前往职位管理" })).toHaveAttribute(
    "href",
    "#positions",
  )
  expect(
    screen.queryByRole("button", { name: "新建职务维度" }),
  ).not.toBeInTheDocument()
})
