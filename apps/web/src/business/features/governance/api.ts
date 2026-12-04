// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { apiDownload, apiRequest, ApiClientError } from "../../client"
import type { CsvImportRow } from "./csv"
import type {
  ImportBatch,
  ImportBatchList,
  ImportEntityType,
  ImportTemplate,
  ExportEntityType,
} from "./types"


export const governanceApi = {
  // EXCEL-OPTIONS-20261201: binary workbook is parsed by the bounded local API, not a new browser library.
  excelTemplate(token: string, entityType: ImportEntityType) {
    return apiDownload(`/api/v1/governance/import-templates/${entityType}/excel`, token)
  },
  async readExcel(token: string, entityType: ImportEntityType, file: File): Promise<string> {
    const response = await fetch(`/api/v1/governance/import-templates/${entityType}/read-excel`, {
      method: "POST", headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/octet-stream" }, body: file,
    })
    if (!response.ok) throw new ApiClientError(response, await response.json().catch(() => null))
    return (await response.json() as { csv: string }).csv
  },
  exportCurrent(token: string, entityType: ExportEntityType) {
    return apiDownload(`/api/v1/governance/exports/${entityType}`, token)
  },

  listBatches(token: string): Promise<ImportBatchList> {
    return apiRequest("/api/v1/governance/import-batches?limit=200&offset=0", token)
  },

  batch(token: string, batchId: string): Promise<ImportBatch> {
    return apiRequest(`/api/v1/governance/import-batches/${batchId}`, token)
  },

  template(token: string, entityType: ImportEntityType): Promise<ImportTemplate> {
    return apiRequest(`/api/v1/governance/import-templates/${entityType}`, token)
  },

  validate(
    token: string,
    payload: {
      readonly entity_type: ImportEntityType
      readonly source_system: string
      readonly source_table: string
      readonly file_name: string
      readonly idempotency_key: string
      readonly rows: readonly CsvImportRow[]
    },
  ): Promise<ImportBatch> {
    return apiRequest("/api/v1/governance/import-batches/validate", token, {
      method: "POST",
      body: payload,
    })
  },

  execute(token: string, batchId: string, reason: string): Promise<ImportBatch> {
    return apiRequest(`/api/v1/governance/import-batches/${batchId}/execute`, token, {
      method: "POST",
      body: { reason },
    })
  },
}
