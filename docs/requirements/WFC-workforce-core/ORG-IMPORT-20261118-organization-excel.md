# 部门Excel导入与模板

需求ID：ORG-IMPORT-20261118；2026-11-18用户明确授权。

## 功能

部门管理 → Excel导入 → 下载Excel模板 → 选择.xlsx文件 → 校验预览 → 确认导入。

- 模板为真实 Excel 工作簿；保留“部门导入”工作表，七列采用中文(english)表头。部门类型、上级部门按下载时的有效资料提供下拉；准确性以预检及提交时的校验为准。
- 字段：组织编号、部门名称、部门类型代码、上级部门编号、生效日期、国家代码、变更原因。
- 编号与上级编号预设文本格式，保留前导零；日期接受YYYY-MM-DD或Excel日期值。
- 仅新增，不覆盖已有部门。文件内父级可位于子级后，按依赖创建；循环或缺失父级拒绝。
- 类型必须存在且启用，父级须在部门生效日有效。只有空库首根可不填父级。
- 不自动推断关联，不导入负责人、法人公司、成本中心；这些关联在创建后从详情维护。
- 预检通过也不写入；确认时重新解析和校验。任一行错误整批回滚，行号对应Excel实际行号。
- 重复提交不覆盖，返回编号已存在；本轮不实现更新导入。

## 安全与权限

模板下载、预检、提交均要求ORGANIZATION_ADMIN；服务器执行鉴权。

上限500行/4MiB压缩文件、16MiB展开总量、128个ZIP条目、压缩比200倍。拒绝公式、宏、外部链接、加密文件、非.xlsx结构、空白/重复编号及错误表头。用openpyxl读取实际单元格，不信任工作表声明的行数。

内部导入编号在组织服务层级锁内校验唯一，创建前赋值，审计/Outbox中的编号保持一致；六位数字编号同时推进原自动编号序列。预检中的序列推进也会回滚。

## API与依赖

- GET `/api/v1/organization-excel/template` 返回xlsx文件。
- POST `/api/v1/organization-excel/import?dry_run=true|false` 请求体为原始xlsx字节，返回total/valid/errors/committed。
- 新增锁定依赖openpyxl 3.1.5、defusedxml 0.7.1及传递依赖et-xmlfile 2.0.0；requirements.lock使用官方PyPI wheel SHA256。
- openpyxl的Python要求为>=3.8，符合本项目Python3.13声明范围；以镜像实际安装/测试为验收依据。
- 官方文档要求使用defusedxml加强XML解析：[openpyxl安全说明](https://openpyxl.readthedocs.io/en/stable/)。发行元数据：[PyPI](https://pypi.org/project/openpyxl/3.1.5/)。
- 依赖升级需重建API/worker镜像。Excel依赖采用延迟加载，旧镜像缺包时仅Excel接口返回503，不使原业务API无法启动。

## 验收

自动化：`apps/api/tests/integration/test_organization_excel_api.py`覆盖真实xlsx模板、前导零、子级在前、预检不写、提交、重放拒绝、错误整批回滚、公式拒绝、循环拒绝、权限与损坏文件。

用户Review：下载模板填写真实部门；确认预检结果与父级关系；确认导入后通过组织树/列表按正确日期查看。未来生效的部门不会出现在当前树中，这是原有时点查看规则。

2026-11-18最终验证：本功能纳入后端51项、前端45项组合回归，全部通过；生产构建通过。新API镜像已部署本机并健康，真实xlsx模板及编号文本格式在运行容器中验证。完整浏览器UAT仍待用户Review。证据及限制见[本轮交付记录](../../review/position-classification-delivery-2026-11-18.md)。
