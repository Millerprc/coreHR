# 上游项目复用初审

日期：2026-11-18。范围：公开仓库说明、许可证和 Frappe HRMS 班次、请假关键实现的抽样审阅；不是全仓逐文件审核。本轮不复制上游业务代码、不更换框架、不上传企业数据。

## 结论

coreHR 目前使用 FastAPI、SQLAlchemy、React、Ant Design。优先借鉴成熟系统的业务边界和测试场景，保留本项目明确的生效日期、多法人、组织关联及界面要求。不能把完整 Frappe HRMS 当成可直接嵌入 FastAPI 的库。

| 对象 | 已检查证据 | 对 coreHR 的处理 |
| --- | --- | --- |
| Frappe HRMS | hooks.py 声明依赖 ERPNext；班次及请假控制器继承 Document 并调用 frappe、ERPNext | 业务设计参考；如需整套复用，应作为替换平台的独立方案评估，而非本轮修复 |
| Frappe Framework | 仓库标注 MIT；提供完整应用框架 | 可评估独立工具的依赖和许可；不在现有后端中再叠加一套 ORM、权限和事务体系 |
| Horilla HR | requirements 使用 Django；仓库 LICENSE 为 LGPL-2.1 | 第二研究样本；不能直接移植 Django 模型和视图到当前后端 |
| OrangeHRM Starter | composer.json 为 PHP / Symfony / Doctrine，前端 Vue 3 / OXD；GPL-3.0-or-later；SubunitAPI 包含组织列表和树模式 | 研究组织 API 的参数校验和列表/树契约；不是当前 Python / React 代码的直接替换件，不能把 Starter 仓库等同于其所有商业版功能 |
| 悟空 HRM | Java / Spring Boot / MyBatis，Vue 2 / Element；根 LICENSE.txt 为定制使用协议 | 国内业务产品研究样本，不直接搬源码；根协议明确企业内部使用需商业授权、衍生分发需许可，与 ux/package.json 的 MIT 声明存在待澄清差异 |

## 按模块处理

- 组织、部门类型：复用 coreHR 已有 OrganizationType 及组织版本引用，补齐维护入口，不能另建同名通用字典造成两套事实来源。
- 详情交互：复用本项目详情组件，按用户本轮决定放进当前页面 Drawer；无需为此引入上游 UI 框架。
- 考勤：优先研究明确方向和无方向打卡的区别、首末配对与每组配对、跨夜班次、缺卡等边界。Frappe ShiftType 明确区分这些策略；先形成需求与验收样例，再决定实现。
- 请假：研究余额台账、重叠、节假日、半天及取消冲销，不能直接照搬上游国家和企业口径。
- 招聘、绩效、薪酬：后续分别做功能差距和算法验证，不用“上游有此模块”替代需求确认。
- 权限、消息、后台任务：检查现有平台边界和测试覆盖，避免引入第二套身份系统或队列。

## 许可证约束

当前根目录 LICENSE 为 coreHR Sustainable Use License，明示非 OSI 开源并限制商业使用；Frappe HRMS 标注 GPL-3.0。是否复制、修改、分发代码必须逐项确认上游条款及组合方式，不能保留自有限制便假定兼容。Horilla 的 LGPL 也不是免除义务的通行证。发布前应做专业许可审查。本轮不替用户决定开源或商业授权路线。

若后续选择直接复用，记录固定提交 SHA、文件路径、依赖、许可证、版权声明、本地修改及回归用例，再进入实现。当前查阅的是浮动分支，不作为固定供应链版本。

## 官方证据

- [Frappe HRMS 仓库与许可](https://github.com/frappe/hrms)
- [HRMS 依赖声明](https://github.com/frappe/hrms/blob/develop/hrms/hooks.py)
- [班次处理](https://github.com/frappe/hrms/blob/develop/hrms/hr/doctype/shift_type/shift_type.py)
- [请假处理](https://github.com/frappe/hrms/blob/develop/hrms/hr/doctype/leave_application/leave_application.py)
- [Frappe Framework](https://github.com/frappe/frappe)
- [Horilla HR](https://github.com/horilla/horilla-hr)
- [Horilla 依赖](https://github.com/horilla/horilla-hr/blob/master/requirements.txt)
- [Horilla 许可证](https://github.com/horilla/horilla-hr/blob/master/LICENSE)
- [OrangeHRM Starter 仓库](https://github.com/orangehrm/orangehrm)
- [OrangeHRM 后端依赖与许可声明](https://github.com/orangehrm/orangehrm/blob/main/src/composer.json)
- [OrangeHRM 前端依赖](https://github.com/orangehrm/orangehrm/blob/main/src/client/package.json)
- [OrangeHRM 组织接口](https://github.com/orangehrm/orangehrm/blob/main/src/plugins/orangehrmAdminPlugin/Api/SubunitAPI.php)
- [悟空 HRM 仓库](https://github.com/WuKongOpenSource/Wukong_HRM)
- [悟空 HRM 根许可](https://github.com/WuKongOpenSource/Wukong_HRM/blob/main/LICENSE.txt)
- [悟空 HRM 前端依赖及许可字段](https://github.com/WuKongOpenSource/Wukong_HRM/blob/main/ux/package.json)
