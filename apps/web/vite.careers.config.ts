// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { defineConfig } from "vite"
import react from "@vitejs/plugin-react"

// 候选人局域网端口只部署门户产物，不包含 HR 后台、源码或开发服务器。
export default defineConfig({
  plugins: [react()],
  publicDir: false,
  build: { outDir: "build/careers", rollupOptions: { input: "careers.html" } },
})
