import { SoftTag as Tag } from "../../components/SoftTag";
import { useMemo } from "react";
import { Button, Card, Col, Row, Table } from "antd";
import { PlusOutlined, ReloadOutlined } from "@ant-design/icons";
import { Link, useNavigate } from "react-router-dom";
import { Chart } from "../../components/Chart";
import { useAsync } from "../../hooks/useAsync";
import {
  getEvaluationDashboard,
  getTaskReport,
} from "../../api/evaluation";
import {
  EmptyState,
  LoadingSkeleton,
  PageError,
  PageLoading,
} from "../../components/PageState";
import { PageHeader } from "../../components/PageHeader";
import { StatCard } from "../../components/StatCard";
import { StatusBadge } from "../../components/StatusTag";
import type { EvaluationTaskSummary } from "../../types/evaluation";
import { agentLabel, dimensionLabel } from "../../types/evaluation";
import { useI18n } from "../../i18n";
import { DimensionRadar, hasAnyScore } from "./components/DimensionRadar";
import {
  FONT,
  formatPercent,
  formatScore,
  scoreColor,
  useChartPalette,
} from "./charts";

export default function EvaluationDashboard() {
  const navigate = useNavigate();
  const palette = useChartPalette();
  const { t } = useI18n();
  const { data, loading, refreshing, error, reload } = useAsync(getEvaluationDashboard);
  const latest = data?.latest_task;
  const reportState = useAsync(
    () => (latest ? getTaskReport(latest.task_id) : Promise.resolve(null)),
    [latest?.task_id],
    { enabled: Boolean(latest?.task_id) }
  );
  const report = reportState.data;

  const trendBars = useMemo(
    () =>
      (data?.recent_tasks ?? [])
        .filter((task) => task.status === "completed" && task.overall_score != null)
        .slice(0, 6)
        .reverse(),
    [data?.recent_tasks]
  );

  const barOption = useMemo(() => {
    if (!trendBars.length) return null;
    return {
      animationDuration: 400,
      textStyle: { fontFamily: FONT, color: palette.text },
      grid: { left: 8, right: 12, top: 24, bottom: 4, containLabel: true },
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        backgroundColor: palette.elevated,
        borderColor: palette.axis,
        textStyle: { color: palette.text, fontSize: 12 },
      },
      xAxis: {
        type: "category",
        data: trendBars.map((task) => task.agent_version || task.name),
        axisTick: { show: false },
        axisLine: { lineStyle: { color: palette.axis } },
        axisLabel: { color: palette.muted, fontSize: 11 },
      },
      yAxis: {
        type: "value",
        max: 100,
        axisLabel: { color: palette.muted, fontSize: 11 },
        splitLine: { lineStyle: { color: palette.grid } },
      },
      series: [
        {
          type: "bar",
        emphasis: { focus: "series" },
          barMaxWidth: 28,
          data: trendBars.map((task) => task.overall_score),
          itemStyle: {
            color: palette.brand,
            borderRadius: [4, 4, 0, 0],
          },
          label: {
            show: true,
            position: "top",
            color: palette.muted,
            fontSize: 11,
            formatter: "{c}",
          },
        },
      ],
    };
  }, [palette, trendBars]);

  if (loading && !data) return <LoadingSkeleton preset="overview" />;
  if (error && !data) return <PageError message={error} onRetry={reload} />;
  if (!data) return null;

  const recentColumns = [
    {
      title: t("任务"),
      dataIndex: "name",
      key: "name",
      ellipsis: true,
      render: (value: string, record: EvaluationTaskSummary) => (
        <Link
          to={`/evaluation/tasks/${record.task_id}`}
          onClick={(e) => e.stopPropagation()}
        >
          {value}
        </Link>
      ),
    },
    {
      title: "Agent",
      key: "agent",
      width: 155,
      render: (_: unknown, record: EvaluationTaskSummary) => (
        <span>
          {agentLabel(record.agent_kind)}
          <span className="muted-inline"> · {record.agent_version}</span>
        </span>
      ),
    },
    {
      title: t("状态"),
      dataIndex: "status",
      key: "status",
      width: 86,
      render: (value: string) => <StatusBadge status={value} />,
    },
    {
      title: t("综合分"),
      dataIndex: "overall_score",
      key: "overall_score",
      width: 76,
      align: "right" as const,
      render: (value: number | null) => (
        <strong style={{ color: scoreColor(value) }}>{formatScore(value)}</strong>
      ),
    },
    {
      title: t("通过率"),
      dataIndex: "pass_rate",
      key: "pass_rate",
      width: 76,
      align: "right" as const,
      render: (value: number | null) => formatPercent(value),
    },
  ];

  return (
    <div>
      {error && data && <PageError message={error} onRetry={reload} />}
      <PageHeader
        title={t("评测总览")}
        description={t("数据集化、可复现、可对比的 Agent 自动化评测")}
        extra={
          <>
            <Button icon={<ReloadOutlined />} loading={loading || refreshing} onClick={reload}>
              {t("刷新")}
            </Button>
            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={() => navigate("/evaluation/tasks?create=1")}
            >
              {t("新建评测")}
            </Button>
          </>
        }
      />

      <Row gutter={[16, 16]}>
        <Col xs={12} lg={6}>
          <StatCard title={t("评测数据集")} value={data.dataset_count} />
        </Col>
        <Col xs={12} lg={6}>
          <StatCard title={t("评测任务")} value={data.task_count} />
        </Col>
        <Col xs={12} lg={6}>
          <StatCard
            title={t("已完成")}
            value={data.completed_count}
            hint={t("{count} 个进行中", { count: data.running_count })}
          />
        </Col>
        <Col xs={12} lg={6}>
          <StatCard title={t("已评测用例")} value={data.total_cases_evaluated} />
        </Col>
      </Row>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} lg={10}>
          <Card
            title={t("最近一次能力画像（适用维度）")}
            style={{ height: "100%" }}
            extra={
              latest ? (
                <Link to={`/evaluation/tasks/${latest.task_id}`}>{t("查看报告")}</Link>
              ) : null
            }
          >
            {!latest ? (
              <EmptyState
                title={t("还没有已完成的评测")}
                description={t("创建评测任务后，这里会展示七维能力雷达图。")}
                action={
                  <Button
                    type="primary"
                    onClick={() => navigate("/evaluation/tasks?create=1")}
                  >
                    {t("新建评测")}
                  </Button>
                }
              />
            ) : reportState.loading && !report ? (
              <PageLoading rows={4} />
            ) : reportState.error ? (
              <PageError
                message={reportState.error}
                onRetry={reportState.reload}
              />
            ) : report && hasAnyScore(report.dimensions) ? (
              <div>
                <div className="eval-score-hero">
                  <span
                    className="eval-score-hero__value"
                    style={{ color: scoreColor(report.overall_score) }}
                  >
                    {formatScore(report.overall_score)}
                  </span>
                  <div>
                    <div className="eval-score-hero__label">{t("综合得分")}</div>
                    <div className="eval-score-hero__meta">
                      {agentLabel(report.agent_kind)} ·{" "}
                      {report.agent_version} · {report.agent_model}
                    </div>
                  </div>
                  <Tag color={report.passed ? "green" : "red"}>
                    {report.passed ? t("达标") : t("未达标")}
                  </Tag>
                </div>
                <DimensionRadar dimensions={report.dimensions} height={280} />
                {report.weakest_dimension && (
                  <div className="chart-note">
                    {t("最薄弱维度：{dimension}（{score}）", {
                      dimension: dimensionLabel(report.weakest_dimension),
                      score: formatScore(report.dimensions[report.weakest_dimension]?.score),
                    })}
                  </div>
                )}
              </div>
            ) : (
              <EmptyState
                title={t("证据不足，无法计算综合分")}
                description={t("所有维度均被标记为 N/A。请检查用例期望、工具与评审模型配置。")}
              />
            )}
          </Card>
        </Col>
        <Col xs={24} lg={14}>
          <Card
            title={t("最近评测")}
            style={{ height: "100%" }}
            extra={<Link to="/evaluation/tasks">{t("全部任务")}</Link>}
          >
            <Table<EvaluationTaskSummary>
              rowKey="task_id"
              className="clickable-table"
              columns={recentColumns}
              dataSource={data.recent_tasks}
              pagination={false}
              size="small"
              scroll={{ x: 500 }}
              onRow={(record) => ({
                onClick: () => navigate(`/evaluation/tasks/${record.task_id}`),
              })}
              locale={{ emptyText: <EmptyState title={t("还没有评测任务")} /> }}
            />
          </Card>
        </Col>
      </Row>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} lg={14}>
          <Card title={t("近期综合分")}>
            {barOption ? (
              <Chart option={barOption} style={{ height: 220 }} notMerge />
            ) : (
              <EmptyState title={t("暂无已完成的评测")} />
            )}
          </Card>
        </Col>
        <Col xs={24} lg={10}>
          <Card title={t("最新维度得分")}>
            {report ? (
              <div className="dimension-list dimension-list--compact">
                {Object.values(report.dimensions)
                  .sort((a, b) => (b.score ?? -1) - (a.score ?? -1))
                  .map((dimension) => (
                    <div className="dimension-row" key={dimension.key}>
                      <div className="dimension-row__head">
                        <span className="dimension-row__name">
                          {dimensionLabel(dimension.key)}
                        </span>
                        <span
                          className="dimension-row__meta"
                          style={{ color: scoreColor(dimension.score) }}
                        >
                          {formatScore(dimension.score)}
                        </span>
                      </div>
                      <div className="score-track">
                        <span
                          className="score-fill"
                          style={{
                            width: `${dimension.score ?? 0}%`,
                            background: scoreColor(dimension.score),
                          }}
                        />
                      </div>
                    </div>
                  ))}
              </div>
            ) : (
              <EmptyState title={t("暂无维度数据")} />
            )}
          </Card>
        </Col>
      </Row>
    </div>
  );
}
