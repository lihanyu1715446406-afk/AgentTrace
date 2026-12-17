// Evaluation Center 与后端 schemas/evaluation_center.py 一一对应。

import { translate } from "../i18n";

export type EvaluationDimensionKey =
  | "task_completion"
  | "tool_calling"
  | "planning"
  | "rag"
  | "memory"
  | "performance_cost"
  | "reliability";

export const DIMENSION_KEYS: EvaluationDimensionKey[] = [
  "task_completion",
  "tool_calling",
  "planning",
  "rag",
  "memory",
  "performance_cost",
  "reliability",
];

export const DIMENSION_LABELS: Record<EvaluationDimensionKey, string> = {
  task_completion: "任务完成能力",
  tool_calling: "工具调用",
  planning: "规划推理",
  rag: "RAG",
  memory: "记忆",
  performance_cost: "性能与成本",
  reliability: "稳定性",
};

export const DEFAULT_DIMENSION_WEIGHTS: Record<EvaluationDimensionKey, number> = {
  task_completion: 25,
  tool_calling: 20,
  planning: 15,
  rag: 10,
  memory: 10,
  performance_cost: 10,
  reliability: 10,
};

export const AGENT_LABELS: Record<string, string> = {
  react: "ReAct Agent",
  planning: "Planning Agent",
  multi_agent: "Multi-Agent Orchestrator",
};

export const TASK_STATUS_LABELS: Record<string, string> = {
  pending: "等待中",
  queued: "排队中",
  running: "运行中",
  paused: "已暂停",
  completed: "已完成",
  failed: "失败",
  cancelled: "已取消",
};

export const CASE_STATUS_LABELS: Record<string, string> = {
  pending: "等待中",
  running: "运行中",
  completed: "已完成",
  failed: "执行失败",
  timeout: "超时",
  skipped: "已跳过",
};

export const SCENARIO_LABELS: Record<string, string> = {
  normal: "正常场景",
  abnormal: "异常场景",
  boundary: "边界场景",
};

export const TOOL_OPTIONS = [
  { value: "trace_query", label: "trace_query（Trace 查询）" },
  { value: "span_query", label: "span_query（Span 查询）" },
  { value: "cost_analysis", label: "cost_analysis（成本分析）" },
  { value: "knowledge_search", label: "knowledge_search（知识检索）" },
  { value: "memory_search", label: "memory_search（记忆检索）" },
];

// ---- 语言相关的展示辅助 ----
// 常量表保留中文原文作为翻译 key；渲染时经 translate() 输出当前语言。
// Agent 名称属于产品标识，保持英文原文。

export function dimensionLabel(key: string): string {
  return translate(DIMENSION_LABELS[key as EvaluationDimensionKey] ?? key);
}

export function agentLabel(kind: string): string {
  return AGENT_LABELS[kind] ?? kind;
}

export function taskStatusLabel(status: string): string {
  return translate(TASK_STATUS_LABELS[status] ?? status);
}

export function caseStatusLabel(status: string): string {
  return translate(CASE_STATUS_LABELS[status] ?? status);
}

export function scenarioLabel(value: string): string {
  return translate(SCENARIO_LABELS[value] ?? value);
}

/** 任务状态筛选选项（全部状态 + 各状态），供 Select 使用 */
export function taskStatusOptions(): Array<{ value: string; label: string }> {
  return [
    { value: "", label: translate("全部状态") },
    ...Object.entries(TASK_STATUS_LABELS).map(([value, label]) => ({
      value,
      label: translate(label),
    })),
  ];
}

/** 工具选项，标签随语言切换 */
export function toolOptions(): Array<{ value: string; label: string }> {
  return TOOL_OPTIONS.map((option) => ({
    value: option.value,
    label: translate(option.label),
  }));
}

export interface MetricScore {
  key: string;
  label: string;
  dimension: string;
  score: number | null;
  applicable: boolean;
  weight: number;
  reason: string | null;
  evidence?: Record<string, unknown> | null;
}

export interface DimensionScore {
  key: string;
  label: string;
  score: number | null;
  weight: number;
  applicable: boolean;
  passed: boolean | null;
  reason: string | null;
  metrics: Record<string, MetricScore>;
}

export interface PerformanceSummary {
  avg_duration_ms: number | null;
  p95_duration_ms: number | null;
  total_tokens: number;
  agent_tokens: number;
  judge_tokens: number;
  total_cost: number | null;
  agent_cost: number | null;
  judge_cost: number | null;
  cost_per_case: number | null;
  tokens_per_case: number | null;
  case_count: number;
}

export interface FailureReason {
  reason: string;
  count: number;
  category?: "execution" | "timeout" | "tool" | "planning" | "retrieval" | "memory" | "quality" | "other";
}

export interface RecommendationResult {
  source: "llm" | "rule";
  items: string[];
  error?: string | null;
}

export interface EvaluationReport {
  task_id: string;
  dataset_id: string;
  dataset_name: string;
  agent_kind: string;
  agent_version: string;
  agent_model: string;
  overall_score: number | null;
  pass_threshold: number;
  passed: boolean | null;
  pass_rate: number | null;
  counts: Record<string, number>;
  dimensions: Record<string, DimensionScore>;
  weakest_dimension: string | null;
  failure_reasons: FailureReason[];
  performance: PerformanceSummary;
  recommendations: RecommendationResult;
  weights_used: Record<string, number>;
  renormalized: boolean;
  insufficient_evidence: boolean;
  generated_at: string;
}

export interface ExpectedToolCall {
  tool_name: string;
  required_args: Record<string, unknown>;
}

export interface EvaluationCase {
  case_id: string;
  dataset_id: string;
  query: string;
  expected_output: string | null;
  golden_answer: string | null;
  expected_task_type: string | null;
  expected_tool_names: string[];
  expected_tool_args: ExpectedToolCall[];
  expected_facts: string[];
  expected_plan_steps: string[];
  expected_document_ids: string[];
  expected_sources: string[];
  expected_memory_keywords: string[];
  dimension_tags: string[];
  tags: string[];
  scenario_type: string;
  metadata: Record<string, unknown> | null;
  enabled: boolean;
  created_at: string;
  updated_at: string;
}

export interface DatasetSummary {
  dataset_id: string;
  name: string;
  description: string | null;
  case_count: number;
  created_at: string;
  updated_at: string;
}

export interface DatasetDetail {
  dataset: DatasetSummary;
  cases: EvaluationCase[];
}

export interface AgentConfigField {
  key: string;
  label: string;
  description: string;
  type: "text" | "integer" | "boolean";
  default?: string | number | boolean | null;
  minimum?: number | null;
  maximum?: number | null;
  max_length?: number | null;
  visible_when?: Record<string, unknown> | null;
}

export interface AgentCatalogItem {
  kind: string;
  label: string;
  description: string;
  default_tools: string[];
  supports_planning: boolean;
  config_fields?: AgentConfigField[];
}

export type EvaluationTaskStatus =
  | "pending"
  | "queued"
  | "running"
  | "paused"
  | "completed"
  | "failed"
  | "cancelled";

export interface EvaluationTaskSummary {
  task_id: string;
  name: string;
  dataset_id: string;
  agent_kind: string;
  agent_version: string;
  agent_model: string;
  status: EvaluationTaskStatus;
  progress: number;
  total_cases: number;
  completed_cases: number;
  passed_cases: number;
  failed_cases: number;
  error_cases: number;
  timeout_cases: number;
  overall_score: number | null;
  pass_rate: number | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface EvaluationTask extends EvaluationTaskSummary {
  project_id: string;
  agent_config: Record<string, unknown>;
  tool_names: string[];
  dimension_weights: Record<string, number>;
  metric_weights: Record<string, number>;
  metric_config: Record<string, unknown>;
  pass_threshold: number;
  enable_llm_judge: boolean;
  judge_model: string;
  judge_min_confidence: number;
  case_timeout_seconds: number;
  max_retries: number;
  report: EvaluationReport | null;
  error_message: string | null;
  updated_at: string;
}

export interface JudgeScore {
  score: number;
  confidence: number;
  reason: string;
  evidence: string;
}

export interface JudgeVerdict {
  correctness: JudgeScore | null;
  completeness: JudgeScore | null;
  plan_reasonableness: JudgeScore | null;
  context_relevance: JudgeScore | null;
  answer_faithfulness: JudgeScore | null;
  overall_pass: boolean | null;
  failure_reasons: string[];
  suggestions: string[];
  not_applicable_reasons: Record<string, string>;
}

export interface CaseAttempt {
  attempt: number;
  status: string;
  duration_ms: number;
  error?: string;
  usage?: Record<string, unknown>;
}

export interface CaseUsage {
  agent?: Record<string, unknown>;
  judge?: Record<string, unknown>;
  total_tokens?: number;
  total_cost?: number | null;
  attempts?: CaseAttempt[];
  trace_error?: string;
}

export interface EvaluationCaseResult {
  result_id: string;
  task_id: string;
  case_id: string;
  trace_id: string | null;
  status: "pending" | "running" | "completed" | "failed" | "timeout" | "skipped";
  input_snapshot: Partial<EvaluationCase>;
  actual_output: string;
  actual_task_type: string | null;
  tool_calls: Array<{
    tool_name: string;
    args: Record<string, unknown>;
    output?: string | null;
    ok: boolean;
    error?: string | null;
    duration_ms?: number | null;
  }>;
  plan: Array<Record<string, unknown>>;
  executed_steps: Array<Record<string, unknown>>;
  replan_count: number;
  knowledge_hits: Array<Record<string, unknown>>;
  memory_hits: Array<Record<string, unknown>>;
  dimensions: Record<string, DimensionScore>;
  metrics: Record<string, MetricScore>;
  overall_score: number | null;
  passed: boolean | null;
  failure_reasons: string[];
  judge: { verdict: JudgeVerdict | null; error: string | null } | null;
  usage: CaseUsage;
  duration_ms: number | null;
  retry_count: number;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface ComparisonRun {
  task_id: string;
  name: string;
  agent_kind: string;
  agent_version: string;
  agent_model: string;
  overall_score: number | null;
  pass_rate: number | null;
  dimension_scores: Record<string, number | null>;
  performance: PerformanceSummary;
  completed_at: string | null;
}

export interface ComparisonResponse {
  comparable: boolean;
  reasons: string[];
  warnings: string[];
  dataset_id: string | null;
  dataset_name: string | null;
  dimensions: string[];
  runs: ComparisonRun[];
  best_run_id: string | null;
}

export interface TrendPoint {
  task_id: string;
  name: string;
  agent_kind: string;
  agent_version: string;
  agent_model: string;
  overall_score: number | null;
  pass_rate: number | null;
  avg_duration_ms: number | null;
  p95_duration_ms: number | null;
  total_tokens: number;
  total_cost: number | null;
  completed_at: string | null;
}

export interface DashboardSummary {
  dataset_count: number;
  task_count: number;
  completed_count: number;
  running_count: number;
  total_cases_evaluated: number;
  latest_task: EvaluationTaskSummary | null;
  recent_tasks: EvaluationTaskSummary[];
}

export interface DatasetImportResult {
  created: number;
  updated: number;
  skipped: number;
  errors: string[];
  dataset: DatasetSummary;
}

export interface EvaluationTaskCreateBody {
  name: string;
  project_id: string;
  dataset_id: string;
  agent_kind: string;
  agent_version: string;
  agent_model?: string | null;
  agent_config?: Record<string, unknown>;
  tool_names?: string[];
  dimension_weights?: Record<string, number>;
  metric_weights?: Record<string, number>;
  metric_config?: Record<string, unknown>;
  pass_threshold?: number;
  enable_llm_judge?: boolean;
  judge_model?: string | null;
  judge_min_confidence?: number;
  case_timeout_seconds?: number;
  max_retries?: number;
}

export interface EvaluationCaseInput {
  case_id?: string | null;
  query: string;
  expected_output?: string | null;
  golden_answer?: string | null;
  expected_task_type?: string | null;
  expected_tool_names?: string[];
  expected_tool_args?: ExpectedToolCall[];
  expected_facts?: string[];
  expected_plan_steps?: string[];
  expected_document_ids?: string[];
  expected_sources?: string[];
  expected_memory_keywords?: string[];
  dimension_tags?: string[];
  tags?: string[];
  scenario_type?: string;
  metadata?: Record<string, unknown> | null;
  enabled?: boolean;
}
