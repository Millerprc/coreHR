// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { ConfigProvider } from "antd"
import zhCN from "antd/locale/zh_CN"
import { createRoot } from "react-dom/client"
import { CareersApp } from "./careers/CareersApp"
import "./careers/careers.css"
// 桌面布局在基础样式之后加载，避免页面同时套用两组外边距。
import "./careers/desktop.css"
import "./careers/site-shell.css"

createRoot(document.getElementById("root")!).render(
  <ConfigProvider locale={zhCN} button={{ autoInsertSpace: false }} theme={{
    token:{colorPrimary:"#ad6400",colorLink:"#925300",borderRadius:9,controlHeight:40},
    components:{Button:{colorPrimary:"#ff9600",colorPrimaryHover:"#ffab28",colorPrimaryActive:"#ef8900",primaryColor:"#251a0c",primaryShadow:"none",fontWeight:600}},
  }}>
    <CareersApp />
  </ConfigProvider>,
)
