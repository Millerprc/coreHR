// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { ConfigProvider } from "antd"
import zhCN from "antd/locale/zh_CN"
import React from "react"
import ReactDOM from "react-dom/client"

import BusinessApp from "./business/BusinessApp"
import { buttonTheme } from "./buttonTheme"
import "./buttons.css"
import { screeningApplicationFromHash } from "./business/navigation"

// 新页仅借同源打开动作继承标签页会话，启动即断开 opener，不传递 URL 凭据。
if (screeningApplicationFromHash(window.location.hash)) window.opener = null

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ConfigProvider
      locale={zhCN}
      button={{ autoInsertSpace: false }}
      theme={{
        // UI-NAV-20261203：已确认的管理端蓝灰设计只作用于管理入口，不覆盖候选人橙色主题。
        components: {
          ...buttonTheme,
          Button: { ...buttonTheme.Button, colorPrimary: "#245cb5", colorLink: "#245cb5" },
          Menu: { darkItemBg: "#0f172a", darkSubMenuItemBg: "#0f172a", darkItemColor: "#cbd5e1",
            darkItemHoverBg: "#172b45", darkItemSelectedBg: "#1e3a5f", itemHeight: 40, itemBorderRadius: 6 },
          Table: { headerBg: "#f4f7fa", headerColor: "#506173", borderColor: "#e2e8f0" },
        },
        token: {
          // Requirement: ORG-PROT-001 — 已批准框架页使用Ant Design主蓝与紧凑圆角Token。
          colorPrimary: "#245cb5",
          colorText: "#192b40",
          colorTextSecondary: "#506173",
          colorBorderSecondary: "#e2e8f0",
          borderRadius: 6,
          colorBgLayout: "#f4f7fa",
          fontFamily: '"Noto Sans SC", "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif',
        },
      }}
    >
      <BusinessApp />
    </ConfigProvider>
  </React.StrictMode>,
)
