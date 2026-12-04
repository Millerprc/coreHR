// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
// UI-BUTTON-20261201: 导航按钮保持次级样式，间距统一为8px并支持换行。
import { Alert, Button, Space } from "antd"

// Requirement: WFC-POSITION-R20261118 — 编制不再保留独立旧职类/序列写入口，统一由职位页面维护。
export function JobArchitecturePanel(_props: {
  token: string
  canAdmin: boolean
  onJobsChanged?: () => Promise<void> | void
}) {
  return (
    <Alert
      type="info"
      showIcon
      title="职位体系已独立维护"
      description={
        <Space wrap size={8}>
          <Button href="#positions">前往职位管理</Button>
          <Button href="#configuration">前往基础资料</Button>
        </Space>
      }
    />
  )
}
