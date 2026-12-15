// Evaluation Center API 封装。

import { apiDelete, apiDownload, apiGet, apiPatch, apiPost } from "./client";
import type {
  AgentCatalogItem,
  ComparisonResponse,
  DashboardSummary,
  DatasetDetail,
  DatasetImportResult,
  DatasetSummary,
  EvaluationCase,
  EvaluationCaseInput,
  EvaluationCaseResult,
  EvaluationReport,
  EvaluationTask,
  EvaluationTaskCreateBody,
  EvaluationTaskSummary,
  TrendPoint,
} from "../types/evaluation";

export function getEvaluationDashboard(): Promise<DashboardSummary> {
  return apiGet("/evaluation/dashboard");
}

export function getAgentCatalog(): Promise<AgentCatalogItem[]> {
  return apiGet("/evaluation/agents");
}

// ---- 数据集 ----
export function listDatasets(): Promise<DatasetSummary[]> {
  return apiGet("/evaluation/datasets");
}

export function getDataset(datasetId: string): Promise<DatasetDetail> {
  return apiGet(`/evaluation/datasets/${encodeURIComponent(datasetId)}`);
}

export function createDataset(body: {
  name: string;
  description?: string | null;
}): Promise<DatasetSummary> {
  return apiPost("/evaluation/datasets", body);
}

export function updateDataset(
  datasetId: string,
  body: { name?: string; description?: string | null }
): Promise<DatasetSummary> {
  return apiPatch(`/evaluation/datasets/${encodeURIComponent(datasetId)}`, body);
}

export function deleteDataset(datasetId: string): Promise<void> {
  return apiDelete(`/evaluation/datasets/${encodeURIComponent(datasetId)}`);
}

export function seedStandardDataset(): Promise<DatasetSummary> {
  return apiPost("/evaluation/datasets/seed-standard", {});
}

export function createCase(
  datasetId: string,
  body: EvaluationCaseInput
): Promise<EvaluationCase> {
  return apiPost(`/evaluation/datasets/${encodeURIComponent(datasetId)}/cases`, body);
}

export function updateCase(
  datasetId: string,
  caseId: string,
  body: Partial<EvaluationCaseInput>
): Promise<EvaluationCase> {
  return apiPatch(
    `/evaluation/datasets/${encodeURIComponent(datasetId)}/cases/${encodeURIComponent(caseId)}`,
    body
  );
}

export function deleteCase(datasetId: string, caseId: string): Promise<void> {
  return apiDelete(
    `/evaluation/datasets/${encodeURIComponent(datasetId)}/cases/${encodeURIComponent(caseId)}`
  );
}

export function importCases(
  datasetId: string,
  body: { format: "json" | "csv"; content: string; mode?: "upsert" | "append" }
): Promise<DatasetImportResult> {
  return apiPost(
    `/evaluation/datasets/${encodeURIComponent(datasetId)}/import`,
    body
  );
}

export function exportDataset(datasetId: string, format: "json" | "csv"): Promise<void> {
  return apiDownload(
    `/evaluation/datasets/${encodeURIComponent(datasetId)}/export?format=${format}`,
    `${datasetId}.${format}`
  );
}

// ---- 任务 ----
export function listEvaluationTasks(params?: {
  status?: string;
  dataset_id?: string;
  agent_kind?: string;
  limit?: number;
  offset?: number;
}): Promise<EvaluationTaskSummary[]> {
  const query = new URLSearchParams();
  if (params?.status) query.set("status", params.status);
  if (params?.dataset_id) query.set("dataset_id", params.dataset_id);
  if (params?.agent_kind) query.set("agent_kind", params.agent_kind);
  if (params?.limit) query.set("limit", String(params.limit));
  if (params?.offset) query.set("offset", String(params.offset));
  const suffix = query.toString();
  return apiGet(`/evaluation/tasks${suffix ? `?${suffix}` : ""}`);
}

export function getEvaluationTask(taskId: string): Promise<EvaluationTask> {
  return apiGet(`/evaluation/tasks/${encodeURIComponent(taskId)}`);
}

export function createEvaluationTask(
  body: EvaluationTaskCreateBody
): Promise<EvaluationTask> {
  return apiPost("/evaluation/tasks", body);
}

export function startEvaluationTask(taskId: string): Promise<EvaluationTask> {
  return apiPost(`/evaluation/tasks/${encodeURIComponent(taskId)}/start`, {});
}

export function pauseEvaluationTask(taskId: string): Promise<EvaluationTask> {
  return apiPost(`/evaluation/tasks/${encodeURIComponent(taskId)}/pause`, {});
}

export function resumeEvaluationTask(taskId: string): Promise<EvaluationTask> {
  return apiPost(`/evaluation/tasks/${encodeURIComponent(taskId)}/resume`, {});
}

export function cancelEvaluationTask(taskId: string): Promise<EvaluationTask> {
  return apiPost(`/evaluation/tasks/${encodeURIComponent(taskId)}/cancel`, {});
}

export function deleteEvaluationTask(taskId: string): Promise<void> {
  return apiDelete(`/evaluation/tasks/${encodeURIComponent(taskId)}`);
}

export function listTaskResults(taskId: string): Promise<EvaluationCaseResult[]> {
  return apiGet(`/evaluation/tasks/${encodeURIComponent(taskId)}/results`);
}

export function getTaskReport(taskId: string): Promise<EvaluationReport> {
  return apiGet(`/evaluation/tasks/${encodeURIComponent(taskId)}/report`);
}

/** Markdown 报告下载地址（交给浏览器直接下载，携带 Content-Disposition）。 */
export function exportTaskReport(taskId: string): Promise<void> {
  return apiDownload(
    `/evaluation/tasks/${encodeURIComponent(taskId)}/export`,
    `${taskId}-report.md`
  );
}

export function getComparison(taskIds: string[]): Promise<ComparisonResponse> {
  const query = taskIds
    .map((id) => `task_ids=${encodeURIComponent(id)}`)
    .join("&");
  return apiGet(`/evaluation/comparison?${query}`);
}

export function getTrend(params?: {
  dataset_id?: string;
  agent_kind?: string;
  agent_version?: string;
  limit?: number;
}): Promise<TrendPoint[]> {
  const query = new URLSearchParams();
  if (params?.dataset_id) query.set("dataset_id", params.dataset_id);
  if (params?.agent_kind) query.set("agent_kind", params.agent_kind);
  if (params?.agent_version) query.set("agent_version", params.agent_version);
  if (params?.limit) query.set("limit", String(params.limit));
  const suffix = query.toString();
  return apiGet(`/evaluation/trend${suffix ? `?${suffix}` : ""}`);
}
