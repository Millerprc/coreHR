// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// BPMS-20261201: GENERATED from Pydantic. Do not edit manually.

export type CanvasPosition = {
  "x": number;
  "y": number;
};

export type Condition = {
  "mode": "all" | "any";
  "rules": Array<ConditionRule>;
};

export type ConditionRule = {
  "field": string;
  "operator": "eq" | "ne" | "gt" | "gte" | "lt" | "lte" | "in" | "not_in" | "exists";
  "value": string | number | number | boolean | Array<string | number | number | boolean | null> | null;
};

export type FieldOption = {
  "label": string;
  "value": string;
};

export type FlowEdge = {
  "source": string;
  "target": string;
  "condition": Condition | null;
  "is_default": boolean;
};

export type FlowNode = {
  "id": string;
  "label": string;
  "type": "start" | "approval" | "simulated_signature" | "condition" | "cc" | "end";
  "assignee_kind": "fixed" | "department_head" | "hrg";
  "assignee_ids": Array<string>;
  "sign_mode": "all" | "any";
  "field_permissions": Record<string, "hidden" | "readonly" | "edit">;
  "position": CanvasPosition | null;
};

export type FormField = {
  "key": string;
  "label": string;
  "type": "text" | "textarea" | "number" | "date" | "select" | "multiselect" | "switch" | "attachment" | "person" | "department" | "position" | "legal_entity" | "dictionary" | "employment" | "agreement" | "contract" | "employee_type";
  "required": boolean;
  "readonly": boolean;
  "group": string | null;
  "span": 1 | 2;
  "options": Array<FieldOption>;
  "min_length": number | null;
  "max_length": number | null;
  "minimum": number | null;
  "maximum": number | null;
  "visible_when": Condition | null;
};

export type FormGroup = {
  "id": string;
  "label": string;
  "columns": 1 | 2;
};

export type BPMSDefinition = {
  "schema_version": 1;
  "code": string;
  "name": string;
  "adapter": "generic" | "transfer" | "preboarding" | "onboarding" | "confirmation" | "intern_conversion" | "outsource_conversion" | "secondment" | "concurrent_assignment" | "termination" | "handover" | "contract_signing" | "contract_renewal" | "recruitment_request";
  "groups": Array<FormGroup>;
  "fields": Array<FormField>;
  "nodes": Array<FlowNode>;
  "edges": Array<FlowEdge>;
};
