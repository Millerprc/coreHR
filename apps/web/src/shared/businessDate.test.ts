// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { expect, it } from "vitest"
import { businessDate, businessLocalToUtc, businessTimestamp } from "./businessDate"

it("北京时间跨日、跨月与跨年不取决于设备时区", () => {
  expect(businessDate(new Date("2026-11-30T15:59:59Z"))).toBe("2026-11-30")
  expect(businessDate(new Date("2026-11-30T16:00:00Z"))).toBe("2026-12-01")
  expect(businessTimestamp("2026-12-31T08:30:00-08:00")).toBe("2027-01-01 00:30:00")
  expect(businessLocalToUtc("2027-01-01T00:00")).toBe("2026-12-31T16:00:00.000Z")
  expect(businessLocalToUtc("2027-01-01T23:59:59.999")).toBe("2027-01-01T15:59:59.999Z")
})
