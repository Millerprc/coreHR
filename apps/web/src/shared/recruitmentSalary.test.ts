// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { expect, it } from "vitest"
import { salaryLabel } from "./recruitmentSalary"

it("两端的千元区间保留小数、币种和计薪周期；缺失值不冒充零薪资", () => {
  expect(salaryLabel({ salary_min: "12000.00", salary_max: 18500, currency: "CNY", salary_period: "month" })).toBe("12–18.5K / 月")
  expect(salaryLabel({ salary_min: 0, salary_max: "900.01", currency: "USD", salary_period: "year" })).toBe("0–0.90001K USD / 年")
  expect(salaryLabel({})).toBe("—")
})
