// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
export type PrivateAccess={token:string;onExpired:()=>void}
export async function privateRequest(access:PrivateAccess,path:string,init:RequestInit={}){
  const headers=new Headers(init.headers);headers.set("Authorization","Bearer "+access.token)
  const res=await fetch("/api/v1/ats/portal/"+path,{...init,headers,credentials:"omit",cache:"no-store"})
  if(res.status===401){access.onExpired();throw Error("请重新登录")}
  if(!res.ok){const error=await res.json().catch(()=>null);throw Error(error?.message??"操作失败，请检查输入并重试")}
  return res
}
