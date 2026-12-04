// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import type { ThemeConfig } from "antd"

// UI-BUTTON-20261201: both entry points share button tokens; keep business handlers
// and each entry's other theme tokens unchanged. No second component library.
export const buttonTheme = {
  Button: {
    controlHeight: 32,
    controlHeightSM: 28,
    controlHeightLG: 40,
    borderRadius: 6,
    borderRadiusSM: 4,
    borderRadiusLG: 6,
    fontWeight: 500,
    contentFontSize: 14,
    contentFontSizeSM: 14,
    contentFontSizeLG: 16,
    paddingInline: 15,
    paddingInlineSM: 7,
    paddingInlineLG: 19,
    iconGap: 8,
    colorPrimary: "#1668dc",
    colorPrimaryHover: "#0958d9",
    colorPrimaryActive: "#003eb3",
    colorLink: "#1668dc",
    colorLinkHover: "#0958d9",
    colorLinkActive: "#003eb3",
    colorError: "#cf1322",
    colorErrorHover: "#a8071a",
    colorErrorActive: "#820014",
    defaultColor: "#344054",
    defaultBorderColor: "#d0d5dd",
    defaultHoverBg: "#f5f8ff",
    defaultHoverColor: "#0958d9",
    defaultHoverBorderColor: "#1668dc",
    defaultActiveColor: "#003eb3",
    defaultActiveBorderColor: "#003eb3",
    defaultShadow: "none",
    primaryShadow: "none",
    dangerShadow: "none",
  },
} satisfies ThemeConfig["components"]
