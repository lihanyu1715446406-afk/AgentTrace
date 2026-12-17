import { SoftTag as Tag } from "../../components/SoftTag";
import { useEffect, useMemo } from "react";
import { useUrlState } from "../../hooks/useUrlState";
import { areaGradient } from "../../utils/echarts";
import { Alert, Card, Segmented, Select, Space, Table } from "antd";
import { Chart } from "../../components/Chart";
import { useAsync } from "../../hooks/useAsync";
import { formatCost, formatDuration, formatNumber } from "../../utils/format";
import {
  getAgentCatalog,
  getComparison,
  getTrend,
  listDatasets,
  listEvaluationTasks,
} from "../../api/evaluation";
import {
  EmptyState,
  LoadingSkeleton,
  PageError,
  PageLoading,
} from "../../components/PageState";
import { PageHeader } from "../../components/PageHeader";
import { TimeText } from "../../components/TimeText";
import { useI18n } from "../../i18n";
import type {
  AgentCatalogItem,
  ComparisonRun,
  DatasetSummary,
} from "../../types/evaluation";
import {
  AGENT_LABELS,
  DIMENSION_KEYS,
  agentLabel,
  dimensionLabel,
} from "../../types/evaluation";
import {
  FONT,
  formatPercent,
  formatScore,
  scoreColor,
  useChartPalette,
} from "./charts";

function runLabel(run: ComparisonRun): string {
  return `${run.name} (${run.agent_version})`;
}

function trendTimeLabel(value: string | null): string {
  if (!value) return "-";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  const pad = (part: number) => String(part).padStart(2, "0");
  return `${pad(date.getMonth() + 1)}/${pad(date.getDate())} ${pad(
    date.getHours()
  )}:${pad(date.getMinutes())}`;
}

export default function EvaluationCompare() {
  const palette = useChartPalette();
  const { t } = useI18n();
  const tasksState = useAsync(() => listEvaluationTasks({ status: "completed", limit: 100 }));
  const datasetsState = useAsync<DatasetSummary[]>(listDatasets);
  const agentsState = useAsync<AgentCatalogItem[]>(getAgentCatalog);
  const tasks = tasksState.data ?? [];
  const datasets = datasetsState.data ?? [];
  const agents = agentsState.data ?? [];
  const { params, update } = useUrlState();
  const selectedIds = [...new Set((params.get("tasks") ?? "").split(",").filter(Boolean))];
  const trendDatasetId = params.get("dataset_id") || undefined;
  const trendAgentKind = params.get("agent_kind") || undefined;
  const requestedMetric = params.get("metric");
  const trendMetric = requestedMetric === "latency" || requestedMetric === "cost" ? requestedMetric : "score";
  // 显式空值表示用户清空，不在刷新后重新选择；仅补充尚不存在的默认值。
  useEffect(() => {
    const defaults: Record<string, string> = {};
    if (!params.has("tasks") && tasks.length >= 2) defaults.tasks = tasks.slice(0, 2).map((task) => task.task_id).join(",");
    if (!params.has("dataset_id") && tasks.length > 0) defaults.dataset_id = tasks[0].dataset_id;
    if (Object.keys(defaults).length) update(defaults);
  }, [tasks, params, update]);

  const selectedKey = selectedIds.join(",");
  const comparisonState = useAsync(
    () =>
      selectedIds.length >= 2
        ? getComparison(selectedIds)
        : Promise.resolve(null),
    [selectedKey],
    { enabled: selectedIds.length >= 2 }
  );
  const comparison = comparisonState.data;
  const trendState = useAsync(
    () =>
      getTrend({
        dataset_id: trendDatasetId,
        agent_kind: trendAgentKind,
        limit: 30,
      }),
    [trendDatasetId, trendAgentKind]
  );
  const trend = trendState.data ?? [];

  // 每个维度的最高分，用于在对比矩阵中标记最优版本
  const bestScores = useMemo(() => {
    const best: Record<string, number | null> = {};
    for (const key of DIMENSION_KEYS) {
      const values = (comparison?.runs ?? [])
        .map((run) => run.dimension_scores[key])
        .filter((value): value is number => value != null);
      best[key] = values.length ? Math.max(...values) : null;
    }
    return best;
  }, [comparison]);

  const taskOptions = tasks.map((task) => ({
    value: task.task_id,
    label: `${task.name} · ${task.agent_version} · ${task.agent_model} (${formatScore(
      task.overall_score
    )})`,
  }));

  const barOption = useMemo(() => {
    if (!comparison?.runs.length) return null;
    const categories = [...DIMENSION_KEYS.map((key) => dimensionLabel(key)), t("综合")];
    return {
      animationDuration: 400,
      textStyle: { fontFamily: FONT, color: palette.text },
      legend: {
        top: 0,
        right: 0,
        textStyle: { color: palette.text, fontSize: 11 },
      },
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        backgroundColor: palette.elevated,
        borderColor: palette.axis,
        textStyle: { color: palette.text, fontSize: 12 },
      },
      grid: { left: 8, right: 12, top: 36, bottom: 4, containLabel: true },
      xAxis: {
        type: "category",
        data: categories,
        axisTick: { show: false },
        axisLine: { lineStyle: { color: palette.axis } },
        axisLabel: { color: palette.muted, fontSize: 11, interval: 0 },
      },
      yAxis: {
        type: "value",
        max: 100,
        axisLabel: { color: palette.muted, fontSize: 11 },
        splitLine: { lineStyle: { color: palette.grid } },
      },
      series: comparison.runs.map((run, index) => ({
        name: runLabel(run),
        type: "bar",
        emphasis: { focus: "series" },
        barMaxWidth: 18,
        data: [
          ...DIMENSION_KEYS.map((key) => run.dimension_scores[key] ?? null),
          run.overall_score ?? null,
        ],
        itemStyle: {
          // 分类色按固定顺序分配；超出已校验色相数量时退回中性灰，不生成新色
          color: palette.series[index] ?? palette.series[palette.series.length - 1],
          borderRadius: [4, 4, 0, 0],
        },
      })),
    };
  }, [comparison, palette, t]);

  const trendOption = useMemo(() => {
    if (!trend.length) return null;
    const config = {
      score: {
        label: t("综合分"),
        data: trend.map((point) => point.overall_score ?? null),
        max: 100,
        axisFormatter: undefined,
        valueFormatter: (value: number) => formatScore(value),
      },
      latency: {
        label: t("平均耗时"),
        data: trend.map((point) => point.avg_duration_ms ?? null),
        max: undefined,
        axisFormatter: (value: number) => formatDuration(value),
        valueFormatter: (value: number) => formatDuration(value),
      },
      cost: {
        label: t("总成本"),
        data: trend.map((point) => point.total_cost ?? null),
        max: undefined,
        axisFormatter: (value: number) => formatCost(value),
        valueFormatter: (value: number) => formatCost(value),
      },
    }[trendMetric];
    return {
      animationDuration: 400,
      textStyle: { fontFamily: FONT, color: palette.text },
      tooltip: {
        trigger: "axis",
        backgroundColor: palette.elevated,
        borderColor: palette.axis,
        textStyle: { color: palette.text, fontSize: 12 },
        formatter: (params: Array<{ dataIndex: number }>) => {
          const point = trend[params[0]?.dataIndex ?? 0];
          if (!point) return "";
          return [
            point.name,
            `${point.agent_version} · ${point.agent_model}`,
            `${t("综合分")}: ${formatScore(point.overall_score)}`,
            `${t("通过率")}: ${formatPercent(point.pass_rate)}`,
            `${t("平均耗时")}: ${formatDuration(point.avg_duration_ms)}`,
            `${t("总成本")}: ${formatCost(point.total_cost)}`,
          ].join("<br/>");
        },
      },
      grid: { left: 8, right: 12, top: 20, bottom: 4, containLabel: true },
      xAxis: {
        type: "category",
        data: trend.map((point) => trendTimeLabel(point.completed_at)),
        axisTick: { show: false },
        axisLine: { lineStyle: { color: palette.axis } },
        axisLabel: { color: palette.muted, fontSize: 11, hideOverlap: true },
      },
      yAxis: {
        type: "value",
        max: config.max,
        min: 0,
        axisLabel: {
          color: palette.muted,
          fontSize: 11,
          formatter: config.axisFormatter,
        },
        splitLine: { lineStyle: { color: palette.grid } },
      },
      series: [
        {
          name: config.label,
          type: "line",
          data: config.data,
          smooth: false,
          symbol: "circle",
          symbolSize: 8,
          lineStyle: { color: palette.brand, width: 2 },
          itemStyle: { color: palette.brand },
          areaStyle: { color: areaGradient(palette.brand) },
          label: {
            show: trend.length <= 8,
            position: "top",
            color: palette.text,
            fontSize: 11,
            formatter: (params: { value: number }) =>
              config.valueFormatter(params.value),
          },
        },
      ],
    };
  }, [palette, trend, trendMetric, t]);

  const comparisonColumns = [
    {
      title: t("评测"),
      key: "run",
      fixed: "left" as const,
      width: 240,
      render: (_: unknown, run: ComparisonRun) => (
        <div>
          <div>{run.name}</div>
          <div className="muted-inline">
            {agentLabel(run.agent_kind)} · {run.agent_version} ·{" "}
            {run.agent_model}
          </div>
        </div>
      ),
    },
    {
      title: t("综合分"),
      dataIndex: "overall_score",
      key: "overall_score",
      width: 90,
      align: "right" as const,
      render: (value: number | null) => (
        <strong style={{ color: scoreColor(value) }}>{formatScore(value)}</strong>
      ),
    },
    {
      title: t("通过率"),
      dataIndex: "pass_rate",
      key: "pass_rate",
      width: 90,
      align: "right" as const,
      render: (value: number | null) => formatPercent(value),
    },
    ...DIMENSION_KEYS.map((key) => ({
      title: dimensionLabel(key),
      key,
      width: 110,
      align: "right" as const,
      render: (_: unknown, run: ComparisonRun) => {
        const value = run.dimension_scores[key];
        const best = bestScores[key];
        const isBest = value != null && best != null && value === best;
        return (
          <span
            className={isBest ? "compare-best tnum" : "tnum"}
            style={{ color: isBest ? undefined : scoreColor(value) }}
          >
            {formatScore(value)}
          </span>
        );
      },
    })),
    {
      title: t("完成时间"),
      dataIndex: "completed_at",
      key: "completed_at",
      width: 120,
      render: (value: string | null) => <TimeText value={value} />,
    },
  ];

  const performanceColumns = [
    {
      title: t("评测"),
      key: "run",
      width: 220,
      render: (_: unknown, run: ComparisonRun) => (
        <div>
          <div>{run.name}</div>
          <div className="muted-inline">
            {run.agent_version} · {run.agent_model}
          </div>
        </div>
      ),
    },
    {
      title: t("平均耗时"),
      key: "avg",
      width: 110,
      align: "right" as const,
      render: (_: unknown, run: ComparisonRun) =>
        formatDuration(run.performance.avg_duration_ms),
    },
    {
      title: t("P95 耗时"),
      key: "p95",
      width: 110,
      align: "right" as const,
      render: (_: unknown, run: ComparisonRun) =>
        formatDuration(run.performance.p95_duration_ms),
    },
    {
      title: "Token",
      key: "tokens",
      width: 100,
      align: "right" as const,
      render: (_: unknown, run: ComparisonRun) =>
        formatNumber(run.performance.total_tokens),
    },
    {
      title: t("总成本"),
      key: "cost",
      width: 100,
      align: "right" as const,
      render: (_: unknown, run: ComparisonRun) =>
        formatCost(run.performance.total_cost),
    },
  ];

  if (tasksState.loading && !tasksState.data)
    return <LoadingSkeleton preset="table" rows={6} />;
  if (tasksState.error) {
    return <PageError message={tasksState.error} onRetry={tasksState.reload} />;
  }

  return (
    <div>
      <PageHeader
        title={t("版本对比")}
        description={t("选择至少两个已完成任务，比较不同 Agent 版本、模型或 Prompt 的评分、耗时与成本差异。")}
      />
      <Card>
        <div className="explorer-toolbar">
          <Select
            mode="multiple"
            style={{ width: 480, maxWidth: "100%" }}
            maxTagCount="responsive"
            placeholder={t("选择至少两个已完成评测任务（建议同一数据集）")}
            value={selectedIds}
            onChange={(value: string[]) => update({ tasks: value.join(",") })}
            aria-label={t("选择对比任务")}
            options={taskOptions}
          />
          <span className="muted-inline">
            {t("对比要求：同一数据集、同一维度权重；否则会标记为不可比。")}
          </span>
        </div>

        {selectedIds.length < 2 ? (
          <EmptyState
            title={t("至少选择两个已完成任务")}
            description={t("用于对比不同 Agent 版本、模型或 Prompt 的评分差异。")}
          />
        ) : comparisonState.loading && !comparison ? (
          <PageLoading rows={6} />
        ) : comparisonState.error ? (
          <PageError
            message={comparisonState.error}
            onRetry={comparisonState.reload}
          />
        ) : comparison ? (
          <div>
            {!comparison.comparable && (
              <Alert
                type="warning"
                showIcon
                message={t("这些任务不可直接对比")}
                description={comparison.reasons.join("; ")}
                style={{ marginBottom: 12 }}
              />
            )}
            {comparison.warnings.length > 0 && (
              <Alert
                type="info"
                showIcon
                message={t("对比提示")}
                description={comparison.warnings.join("; ")}
                style={{ marginBottom: 12 }}
              />
            )}
            <Space wrap style={{ marginBottom: 12 }}>
              {comparison.dataset_name && (
                <Tag>{t("数据集：{name}", { name: comparison.dataset_name })}</Tag>
              )}
              {comparison.best_run_id && (
                <Tag color="green">
                  {t("最高分：{name}", {
                    name:
                      comparison.runs.find((run) => run.task_id === comparison.best_run_id)
                        ?.name ?? comparison.best_run_id,
                  })}
                </Tag>
              )}
            </Space>
            {barOption && comparison.comparable ? (
              <div>
                <Chart option={barOption} style={{ height: 340 }} notMerge />
                <div className="chart-note">
                  {t("N/A 维度留空，具体得分与 N/A 原因以表格为准。")}
                </div>
              </div>
            ) : (
              <EmptyState title={t("暂无可对比的图表数据")} />
            )}
            <Table<ComparisonRun>
              rowKey="task_id"
              columns={comparisonColumns}
              dataSource={comparison.runs}
              pagination={false}
              size="small"
              scroll={{ x: 1350 }}
              style={{ marginTop: 16 }}
            />
            <div className="section-title">{t("性能与成本")}</div>
            <Table<ComparisonRun>
              rowKey="task_id"
              columns={performanceColumns}
              dataSource={comparison.runs}
              pagination={false}
              size="small"
              scroll={{ x: 720 }}
            />
          </div>
        ) : null}
      </Card>

      <Card
        title={t("历史趋势")}
        style={{ marginTop: 16 }}
        extra={
          <Space wrap>
            <Segmented
              size="small"
              value={trendMetric}
              onChange={(value) =>
                update({ metric: String(value) })
              }
              options={[
                { label: t("综合分"), value: "score" },
                { label: t("平均耗时"), value: "latency" },
                { label: t("总成本"), value: "cost" },
              ]}
            />
            <Select
              allowClear
              style={{ width: 200 }}
              placeholder={t("全部数据集")}
              value={trendDatasetId}
              onChange={(value) => update({ dataset_id: value ?? "" })}
              aria-label={t("趋势数据集筛选")}
              options={datasets.map((dataset) => ({
                value: dataset.dataset_id,
                label: dataset.name,
              }))}
            />
            <Select
              allowClear
              style={{ width: 190 }}
              placeholder={t("全部 Agent")}
              value={trendAgentKind}
              onChange={(value) => update({ agent_kind: value })}
              aria-label={t("趋势 Agent 筛选")}
              options={(agents.length
                ? agents
                : Object.keys(AGENT_LABELS).map((kind) => ({
                    kind,
                    label: agentLabel(kind),
                    description: "",
                    default_tools: [],
                    supports_planning: false,
                  }))
              ).map((agent) => ({ value: agent.kind, label: agent.label }))}
            />
          </Space>
        }
      >
        {trendState.loading && !trendState.data ? (
          <PageLoading rows={4} />
        ) : trendState.error ? (
          <PageError message={trendState.error} onRetry={trendState.reload} />
        ) : trendOption ? (
          <Chart option={trendOption} style={{ height: 280 }} notMerge />
        ) : (
          <EmptyState title={t("暂无历史数据")} />
        )}
      </Card>
    </div>
  );
}
