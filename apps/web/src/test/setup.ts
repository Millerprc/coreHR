// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import "@testing-library/jest-dom/vitest"
import { configure } from "@testing-library/react"

// Requirement: D-119 延续 —— testing-library 的 ``waitFor`` 默认只等 **1000ms**。
// antd 6 的组件在 jsdom 里渲染很重（``getByRole`` 单次实测 4.8~5.0 秒，见 D-119.1），
// 机器一有负载，「保存」按钮从 disabled 翻成 enabled 这类状态翻转就可能超过 1 秒 ——
// 断言本身没错，是**等待窗口太紧**，表现为随机变红。
// 这里把异步等待窗口统一放宽到 10 秒；**断言一条不动**。
configure({ asyncUtilTimeout: 10_000 })

