// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// 候选人和员工共用字段键、中文名及长度，避免预入职时拆解自由文本。
export type Kind = "work" | "project" | "education"
export interface Field { code: string; label: string; masked?: boolean; long?: boolean; max: number }
export const configs: Record<Kind, { title: string; resource: string; recordType: string; start: string; end: string; fields: Field[] }> = {
  work: { title: "工作经历", resource: "work-experiences", recordType: "work_experience", start: "work_start_date", end: "work_end_date", fields: [
    { code: "employer_name", label: "公司名称", masked: true, max: 300 }, { code: "job_title", label: "职务", masked: true, max: 200 }, { code: "job_description", label: "职务描述", masked: true, long: true, max: 3000 },
  ] },
  project: { title: "项目经历", resource: "project-experiences", recordType: "project_experience", start: "project_start_date", end: "project_end_date", fields: [
    { code: "project_name", label: "项目名称", masked: true, max: 300 }, { code: "project_responsibilities", label: "项目职责", masked: true, long: true, max: 3000 },
  ] },
  education: { title: "教育情况", resource: "education-records", recordType: "education", start: "study_start_date", end: "study_end_date", fields: [
    { code: "education_level_code", label: "学历", max: 50 }, { code: "institution_name", label: "学校全称", masked: true, max: 300 }, { code: "major_name", label: "专业", masked: true, max: 200 }, { code: "education_description", label: "学校经历内容", masked: true, long: true, max: 3000 },
  ] },
}
