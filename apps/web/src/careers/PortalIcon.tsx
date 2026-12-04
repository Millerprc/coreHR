// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// 候选人三个主入口在移动底栏和桌面导航共用一套线性图标。
const paths={
  jobs:"M3 7h18v14H3z M8 7V4h8v3 M3 12q9 5 18 0 M10 14h4",
  messages:"M5 16c2-2 2-3 2-7a5 5 0 0 1 10 0c0 4 0 5 2 7H5z M10 19a2 2 0 0 0 4 0",
  me:"M20 21a8 8 0 0 0-16 0 M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0",
  campus:"m2 8 10-5 10 5-10 5z M6 11v5q6 5 12 0v-5 M22 8v8",
  compass:"M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M16 8l-3 5-5 3 3-5z",
  search:"M16 10a6 6 0 1 1-12 0 6 6 0 1 1 12 0 M15 15l6 6",
}
export function PortalIcon({name}:{name:keyof typeof paths}){
  return <svg aria-hidden="true" focusable="false" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d={paths[name]}/></svg>
}
