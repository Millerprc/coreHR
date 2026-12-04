// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// UTC+8 业务日不随浏览器时区改变；接口时间戳仍用 UTC，纯日期不再做时区转换。
export function businessWallTime(instant: Date = new Date()): string {
  return new Date(instant.getTime() + 8 * 60 * 60 * 1000).toISOString().slice(0, 19)
}

export function businessDate(instant?: Date): string {
  return businessWallTime(instant).slice(0, 10)
}

export function businessLocalToUtc(wallTime: string): string {
  return new Date(wallTime + "+08:00").toISOString()
}

export function businessTimestamp(value: string): string {
  const instant = new Date(value)
  return Number.isNaN(instant.getTime()) ? value : businessWallTime(instant).replace("T", " ")
}
