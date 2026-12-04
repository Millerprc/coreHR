// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { Tabs, Typography } from "antd"
import { FlatDictionaryEditor } from "./PeopleBasicData"
import { CampusBatchManager } from "./CampusBatchManager"
import { RecruitmentHomeContent } from "./RecruitmentHomeContent"

export function RecruitmentBasicData({ token }: { token: string }) {
  const dictionaries = [
    ["RECRUITMENT_TYPE", "招聘类型", "需求单引用已启用的招聘类型；修改名称不改变类型编号。"],
    ["RECRUITMENT_SOURCE", "数据来源", "维护候选人投递的来源，与职位所属招聘类型分开。"],
    ["RECRUITMENT_STAGE", "应聘阶段", "维护面向招聘业务的阶段资料；新增资料不会自动新增流程节点。"],
  ] as const
  return <section className="workspace-section">
    <Typography.Title level={2}>招聘基础资料</Typography.Title>
    <Tabs items={[...dictionaries.map(([code, title, help]) => ({
      key: code, label: title, children: <FlatDictionaryEditor token={token} title={title} help={help}
        endpoint={`/api/v1/ats/dictionaries/${code}/items`} />,
    })), {key:"CAMPUS_BATCH",label:"校招批次",children:<CampusBatchManager token={token}/>},
      {key:"home-content",label:"首页运营",children:<RecruitmentHomeContent token={token}/>}]} />
  </section>
}
