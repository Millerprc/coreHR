# 文档与实际功能核对｜2026-12-03

范围是 **coreHR 当前工作树**，含未提交的项目文档。不扫描同级 Frappe 等第三方项目、旧 EHR 数据、依赖包和临时构建缓存。核对开始时盘点到 156 份 Markdown（其中 152 份在 docs，另含根目录及本机私有包说明）。同时核对有关的画板登记 JSON、BPMS 契约、模板说明和运行配置；CSV、图片、SQL 和历史测试输出是附件证据，不是一份份上线声明。

## 从哪里查看当前能力

| 对象 | 当前行为 / 容易误读的边界 | 核对入口 |
|---|---|---|
| 组织与人员 | 汇报关系在人员中心；历史花名册并入员工档案时点查询。组织和人员分别提供各自的基础资料入口。 | [实际菜单](../../apps/web/src/business/navigation.ts)、[统一时点查询](../requirements/WFC-workforce-core/PEOPLE-TIMEPOINT-20261201-unified-person-workspace.md) |
| 编制 | 月度快照区查既有批次和明细，修订保留原批次。不把目标中的自动调度写成已运行。 | [月度快照](../requirements/WFC-workforce-core/HEADCOUNT-monthly-snapshot.md) |
| 导入 | 业务入口使用专用 Excel 模板；有明确兼容约定的保留 CSV。数据治理 CSV 是另一条路径，员工导入不等于全档案迁移。 | [动态模板](../requirements/EXCEL-OPTIONS-20261201.md)、[员工初始化](../requirements/WFC-workforce-core/EMP-IMPORT-20261130-employee-initialization.md) |
| 招聘 | 候选人按人，应聘记录按次。本日后续更新：应聘环节卡、新列表及面试和 Offer 环节入口已实现；完整邀约、定薪、发函及报表仍按 PRD 分项验收。 | [招聘 PRD](../requirements/ATS/ATS-招聘管理产品需求.md)、[候选人展示实现](../../apps/api/src/hris/modules/workflow/ats_candidate_view.py)、[画板登记](pen-artboard-registry.json) |
| 流程与生命周期 | 表单、画布和流程配置在流程中心；生命周期保留五个业务台账。模拟签署节点不是真实电子签。场景已列出不等于企业审批链已配置、验收。 | [BPMS 操作指南](../requirements/BPMS/BPMS-20261201-operation-guide.md)、[场景清单](../requirements/BPMS/BPMS-SCENARIOS-20261201.md) |
| 门户与权限 | 候选人 PC/移动门户不同于员工自助；独立门户端口是可选部署。账号权限、数据范围、模块授权、企业引擎是不同前提。 | [门户验收](../requirements/ATS/ATS-候选人门户与校招批次验收.md)、[现行架构](../architecture/product-architecture.md)、[业务运行手册](../implementation/business-runbook.md) |
| 考勤、薪酬与容量 | 考勤规则、排班、余额和冻结不能证明可直接用于正式发薪；万人并发、生产灾备和多库兼容也不能由开发栈推定。 | [第三阶段规格](../01-foundation/14-第三阶段需求规格.md)、[非功能验收输入](../input-packs/09-nonfunctional-acceptance-input.md) |

## 如何使用其余材料

- **现行决策与需求**：[正式文档目录](../01-foundation/00-正式文档目录.md)、ADR 和模块需求仍有效。已批准但未实现的需求单独标注，不把实际缺口改写为需求取消。
- **输入材料**：企业输入包、原始码表、EHR 的 [114 表处置](../migration/ehr-source-table-disposition.md) 和[装配方案](../migration/ehr-corehr-assembly-plan.md)用于映射与确认。列入清单不代表全量导入，更不代表真实人员迁移完成。
- **证据材料**：delivery 回执、日期化 review、设计截图和 ADR 附件按当时环境保留。已有 [12 月代码审计](code-audit-2026-12-03.md) 和[针对性复测](../delivery/2026-12-03-业务日期与仓库审计复测.md)不能替代本次版本的全量 CI 或用户验收。
- **撤下的入口**：[本次归档清单](../archive/2026-12-03-doc-reconciliation/README.md)。同名新架构说明与旧稿分开，计划、工具笔记和上线前说明不再作为当前指引。

本轮是文档审计：验证文档指向、文件路径与代码契约，不是重新执行全部用户旅程、生产演练或全套自动化。未修改业务代码和数据库。

**仍需改界面的差异：**「数据治理 → 导出当前主数据」提示“不包含人员”，但选择人员基础档案确实会导出工号和姓名（含曾用名），不是匿名文件。已修订[运行手册](../implementation/business-runbook.md)，未改变权限、导出范围或页面提示。依据：[导出页面](../../apps/web/src/business/features/governance/GovernanceWorkspace.tsx)、[导出实现](../../apps/api/src/hris/modules/platform/master_data_export.py)。
