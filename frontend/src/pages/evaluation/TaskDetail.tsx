import { MetricValue } from "../../components/MetricValue";
import { SoftTag as Tag } from "../../components/SoftTag";
import { useEffect, useState } from "react";
import {
  Alert,
  Button,
  Card,
  Col,
  Descriptions,
  Popconfirm,
  Progress,
  Row,
  Space,
  Table,
  Typography,
} from "antd";
import {
  ArrowLeftOutlined,
  DeleteOutlined,
  DownloadOutlined,
  PauseCircleOutlined,
  PlayCircleOutlined,
  ReloadOutlined,
  StopOutlined,
} from "@ant-design/icons";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useAsync } from "../../hooks/useAsync";
import { useProject } from "../../context/ProjectContext";
import {
  cancelEvaluationTask,
  deleteEvaluationTask,
  exportTaskReport,
  getEvaluationTask,
  listDatasets,
  listTaskResults,
  pauseEvaluationTask,
  resumeEvaluationTask,
  startEvaluationTask,
} from "../../api/evaluation";
import {
  EmptyState,
  LoadingSkeleton,
  PageError,
} from "../../components/PageState";
import { StatusBadge } from "../../components/StatusTag";
import { TimeText } from "../../components/TimeText";
import {
  formatCost,
  formatDateTime,
  formatDuration,
  formatNumber,
} from "../../utils/format";
import type {
  DatasetSummary,
  EvaluationCaseResult,
} from "../../types/evaluation";
import { AGENT_LABELS, DIMENSION_LABELS } from "../../types/evaluation";
import { formatPercent, formatScore, scoreColor } from "./charts";
import { DimensionRadar, hasAnyScore } from "./components/DimensionRadar";
import { DimensionProgress } from "./components/DimensionProgress";
import { CaseResultDrawer } from "./components/CaseResultDrawer";

const { Text } = Typography;

function CountTile({ label, value }: { label: string; value: number | string }) {
  return (
    <div className="count-tile">
      <div className="count-tile__value">{value}</div>
      <div className="count-tile__label">{label}</div>
    </div>
  );
}

export default function EvaluationTaskDetail() {
  const { taskId = "" } = useParams();
  const navigate = useNavigate();
  const { projectId } = useProject();
  const [actionError, setActionError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [selectedResult, setSelectedResult] =
    useState<EvaluationCaseResult | null>(null);

  const taskState = useAsync(() => getEvaluationTask(taskId), [taskId]);
  const resultsState = useAsync(() => listTaskResults(taskId), [taskId]);
  const datasetsState = useAsync<DatasetSummary[]>(listDatasets);
  const task = taskState.data;
  const results = resultsState.data ?? [];
  const report = task?.report ?? null;
  const weakestDimension = report?.weakest_dimension ?? null;
  const weakestCases = weakestDimension
    ? results
        .filter((item) => item.dimensions[weakestDimension]?.score != null)
        .sort(
          (a, b) =>
            (a.dimensions[weakestDimension]?.score ?? 101) -
            (b.dimensions[weakestDimension]?.score ?? 101)
        )
        .slice(0, 3)
    : [];
  const datasetName =
    datasetsState.data?.find((item) => item.dataset_id === task?.dataset_id)?.name ??
    task?.dataset_id;
  const active = task
    ? ["queued", "running", "paused"].includes(task.status)
    : false;
  const reloadTask = taskState.reload;
  const reloadResults = resultsState.reload;

  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(() => {
      reloadTask();
      reloadResults();
    }, 2500);
    return () => window.clearInterval(timer);
  }, [active, reloadResults, reloadTask]);

  const runAction = async (action: () => Promise<unknown>) => {
    setActionError(null);
    setBusy(true);
    try {
      await action();
      taskState.reload();
      resultsState.reload();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  if (taskState.loading && !task) return <LoadingSkeleton preset="detail" rows={8} />;
  if (taskState.error && !task) {
    return <PageError message={taskState.error} onRetry={taskState.reload} />;
  }
  if (!task) return null;

  const actionButtons = (
    <Space wrap>
      {["pending", "failed", "cancelled"].includes(task.status) && (
        <Button
          type="primary"
          icon={<PlayCircleOutlined />}
          loading={busy}
          onClick={() =>
            runAction(() => startEvaluationTask(task.task_id))
          }
        >
          {task.status === "pending" ? "启动评测" : "重新启动"}
        </Button>
      )}
      {["queued", "running"].includes(task.status) && (
        <Button
          icon={<PauseCircleOutlined />}
          loading={busy}
          onClick={() => runAction(() => pauseEvaluationTask(task.task_id))}
        >
          暂停
        </Button>
      )}
      {task.status === "paused" && (
        <Button
          type="primary"
          icon={<PlayCircleOutlined />}
          loading={busy}
          onClick={() => runAction(() => resumeEvaluationTask(task.task_id))}
        >
          恢复
        </Button>
      )}
      {["queued", "running", "paused"].includes(task.status) && (
        <Popconfirm
          title="取消这次评测？"
          description="已完成用例的 Trace 会保留。"
          onConfirm={() => runAction(() => cancelEvaluationTask(task.task_id))}
        >
          <Button danger icon={<StopOutlined />} loading={busy}>
            取消
          </Button>
        </Popconfirm>
      )}
      {report && (
        <Button
          icon={<DownloadOutlined />}
          onClick={() => void exportTaskReport(task.task_id)}
        >
          下载 Markdown 报告
        </Button>
      )}
      <Button
        icon={<ReloadOutlined />}
        loading={taskState.loading || taskState.refreshing}
        onClick={() => {
          taskState.reload();
          resultsState.reload();
        }}
      >
        刷新
      </Button>
      <Popconfirm
        title="删除这个评测任务？"
        description="逐用例结果会删除，Trace 证据保留。"
        onConfirm={() =>
          runAction(async () => {
            await deleteEvaluationTask(task.task_id);
            navigate("/evaluation/tasks");
          })
        }
      >
        <Button danger type="text" icon={<DeleteOutlined />} />
      </Popconfirm>
    </Space>
  );

  const resultColumns = [
    {
      title: "用例",
      dataIndex: "case_id",
      key: "case_id",
      ellipsis: true,
    },
    {
      title: "状态",
      dataIndex: "status",
      key: "status",
      width: 100,
      render: (value: string) => <StatusBadge status={value} />,
    },
    {
      title: "得分",
      dataIndex: "overall_score",
      key: "overall_score",
      width: 80,
      align: "right" as const,
      render: (value: number | null) => (
        <strong style={{ color: scoreColor(value) }}>{formatScore(value)}</strong>
      ),
    },
    {
      title: "判定",
      dataIndex: "passed",
      key: "passed",
      width: 80,
      render: (value: boolean | null) =>
        value == null ? (
          "-"
        ) : (
          <Tag color={value ? "green" : "red"}>{value ? "通过" : "未通过"}</Tag>
        ),
    },
    {
      title: "耗时",
      dataIndex: "duration_ms",
      key: "duration_ms",
      width: 90,
      align: "right" as const,
      render: (value: number | null) => formatDuration(value),
    },
    {
      title: "重试",
      dataIndex: "retry_count",
      key: "retry_count",
      width: 70,
      align: "right" as const,
    },
    {
      title: "Trace",
      dataIndex: "trace_id",
      key: "trace_id",
      width: 190,
      ellipsis: true,
      render: (value: string | null) =>
        value ? (
          <Link
            to={`/traces/${value}`}
            className="tnum"
            title={value}
            style={{ whiteSpace: "nowrap", fontFamily: "var(--at-mono)" }}
          >
            {value}
          </Link>
        ) : (
          <span className="muted-inline">无</span>
        ),
    },
    {
      title: "操作",
      key: "action",
      width: 80,
      render: (_: unknown, record: EvaluationCaseResult) => (
        <Button size="small" type="link" onClick={() => setSelectedResult(record)}>
          详情
        </Button>
      ),
    },
  ];

  return (
    <div>
      {taskState.error && <PageError message={taskState.error} onRetry={taskState.reload} />}
      <Card
        title={
          <Space wrap>
            <Button
              size="small"
              type="text"
              icon={<ArrowLeftOutlined />}
              onClick={() => navigate("/evaluation/tasks")}
            >
              返回
            </Button>
            <span>{task.name}</span>
            <StatusBadge status={task.status} />
            {report?.passed != null && (
              <Tag color={report.passed ? "green" : "red"}>
                {report.passed ? "达标" : "未达标"}
              </Tag>
            )}
          </Space>
        }
        extra={actionButtons}
      >
        {actionError && (
          <Alert
            type="error"
            showIcon
            message={actionError}
            closable
            onClose={() => setActionError(null)}
            style={{ marginBottom: 12 }}
          />
        )}
        {task.error_message && (
          <Alert
            type="error"
            showIcon
            message={task.error_message}
            style={{ marginBottom: 12 }}
          />
        )}
        <Descriptions column={{ xs: 1, sm: 2, lg: 3 }} size="small" className="meta-strip">
          <Descriptions.Item label="任务 ID">
            <span className="tnum">{task.task_id}</span>
          </Descriptions.Item>
          <Descriptions.Item label="数据集">{datasetName}</Descriptions.Item>
          <Descriptions.Item label="Agent">
            {AGENT_LABELS[task.agent_kind] ?? task.agent_kind}
          </Descriptions.Item>
          <Descriptions.Item label="版本">{task.agent_version}</Descriptions.Item>
          <Descriptions.Item label="被测模型">{task.agent_model}</Descriptions.Item>
          <Descriptions.Item label="被测 Agent 参数" span={3}>
            <details>
              <summary>查看本次运行使用的配置</summary>
              <pre
                style={{
                  margin: "8px 0 0",
                  maxHeight: 220,
                  overflow: "auto",
                  whiteSpace: "pre-wrap",
                }}
              >
                {JSON.stringify(task.agent_config, null, 2)}
              </pre>
            </details>
          </Descriptions.Item>
          <Descriptions.Item label="评审模型">
            {task.enable_llm_judge ? task.judge_model : "未启用"}
          </Descriptions.Item>
          <Descriptions.Item label="及格阈值">
            {task.pass_threshold}
          </Descriptions.Item>
          <Descriptions.Item label="单用例超时">
            {task.case_timeout_seconds}s
          </Descriptions.Item>
          <Descriptions.Item label="重试次数">
            {task.max_retries}
          </Descriptions.Item>
          <Descriptions.Item label="开始时间">
            {formatDateTime(task.started_at)}
          </Descriptions.Item>
          <Descriptions.Item label="结束时间">
            {formatDateTime(task.completed_at)}
          </Descriptions.Item>
          <Descriptions.Item label="创建时间">
            <TimeText value={task.created_at} />
          </Descriptions.Item>
        </Descriptions>

        <div style={{ marginTop: 16 }}>
          <Progress
            percent={Math.round(task.progress)}
            trailColor="var(--at-track)"
            status={
              task.status === "failed"
                ? "exception"
                : task.status === "completed"
                  ? "success"
                  : "active"
            }
          />
          <div className="muted-inline">
            已处理 {task.completed_cases}/{task.total_cases} · 通过{" "}
            {task.passed_cases} · 质量失败 {task.failed_cases} · 执行错误{" "}
            {task.error_cases} · 超时 {task.timeout_cases}
          </div>
        </div>
      </Card>

      {report ? (
        <>
          <div className="detail-stats" style={{ marginTop: 16 }}>
            <div className="detail-stat">
              <div className="detail-stat__label">综合得分</div>
              <div
                className="detail-stat__value"
                style={{ color: scoreColor(report.overall_score) }}
              >
                {formatScore(report.overall_score)}
              </div>
            </div>
            <div className="detail-stat">
              <div className="detail-stat__label">实际通过率</div>
              <div className="detail-stat__value">
                <MetricValue text={formatPercent(report.pass_rate)} />
              </div>
            </div>
            <div className="detail-stat">
              <div className="detail-stat__label">平均耗时 / P95</div>
              <div className="detail-stat__value" style={{ fontSize: 16 }}>
                <MetricValue text={formatDuration(report.performance.avg_duration_ms)} /> /{" "}
                <MetricValue text={formatDuration(report.performance.p95_duration_ms)} />
              </div>
            </div>
            <div className="detail-stat">
              <div className="detail-stat__label">总成本</div>
              <div className="detail-stat__value" style={{ fontSize: 16 }}>
                <MetricValue text={formatCost(report.performance.total_cost)} />
              </div>
            </div>
          </div>

          <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
            <Col xs={24} lg={10}>
              <Card title="能力雷达（适用维度）" style={{ height: "100%" }}>
                {hasAnyScore(report.dimensions) ? (
                  <DimensionRadar dimensions={report.dimensions} height={300} />
                ) : (
                  <EmptyState title="证据不足，无法绘制能力画像" />
                )}
              </Card>
            </Col>
            <Col xs={24} lg={14}>
              <Card title="维度得分与权重" style={{ height: "100%" }}>
                <DimensionProgress
                  dimensions={report.dimensions}
                  weights={report.weights_used}
                />
                {report.renormalized && (
                  <Alert
                    type="info"
                    showIcon
                    message="部分维度为 N/A，综合分已按剩余权重重新归一化"
                    style={{ marginTop: 12 }}
                  />
                )}
              </Card>
            </Col>
          </Row>

          <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
            <Col xs={24} lg={12}>
              <Card title="用例统计">
                <div className="count-grid">
                  <CountTile label="总用例" value={report.counts.total ?? 0} />
                  <CountTile
                    label="已完成"
                    value={report.counts.completed ?? 0}
                  />
                  <CountTile label="通过" value={report.counts.passed ?? 0} />
                  <CountTile label="未通过" value={report.counts.failed ?? 0} />
                  <CountTile label="超时" value={report.counts.timeout ?? 0} />
                  <CountTile label="跳过" value={report.counts.skipped ?? 0} />
                </div>
                <Descriptions column={1} size="small" style={{ marginTop: 16 }}>
                  <Descriptions.Item label="Token 消耗">
                    {formatNumber(report.performance.total_tokens)}（Agent{" "}
                    {formatNumber(report.performance.agent_tokens)} / 评审{" "}
                    {formatNumber(report.performance.judge_tokens)}）
                  </Descriptions.Item>
                  <Descriptions.Item label="单用例成本">
                    {formatCost(report.performance.cost_per_case)}
                  </Descriptions.Item>
                  <Descriptions.Item label="单用例 Token">
                    {formatNumber(report.performance.tokens_per_case ?? 0)}
                  </Descriptions.Item>
                  <Descriptions.Item label="最薄弱维度">
                    {report.weakest_dimension
                      ? `${DIMENSION_LABELS[report.weakest_dimension as keyof typeof DIMENSION_LABELS] ?? report.weakest_dimension}（${formatScore(
                          report.dimensions[report.weakest_dimension]?.score
                        )}）`
                      : "无"}
                  </Descriptions.Item>
                </Descriptions>
              </Card>
            </Col>
            <Col xs={24} lg={12}>
              <Card title="失败原因与优化建议">
                {report.failure_reasons.length > 0 ? (
                  <ul className="plain-list">
                    {report.failure_reasons.map((item) => (
                      <li key={item.reason}>
                        {item.reason}
                        <Tag style={{ marginLeft: 8 }}>{item.category ?? "other"}</Tag>
                        <Tag style={{ marginLeft: 8 }}>{item.count} 次</Tag>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <Text type="secondary">没有记录失败原因。</Text>
                )}
                <div className="section-title">
                  优化建议
                  <Tag
                    color={report.recommendations.source === "llm" ? "blue" : "default"}
                    style={{ marginLeft: 8 }}
                  >
                    {report.recommendations.source === "llm" ? "AI 生成" : "规则建议"}
                  </Tag>
                </div>
                {report.recommendations.error && (
                  <Alert
                    type="warning"
                    showIcon
                    message="AI 建议生成失败，已回退到规则建议"
                    description={report.recommendations.error}
                    style={{ marginBottom: 8 }}
                  />
                )}
                <ol className="plain-list">
                  {report.recommendations.items.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ol>
                {weakestDimension && weakestCases.length > 0 && (
                  <>
                    <div className="section-title">最薄弱维度的低分用例</div>
                    <ul className="plain-list">
                      {weakestCases.map((item) => (
                        <li key={item.result_id}>
                          {item.case_id}（
                          {formatScore(item.dimensions[weakestDimension]?.score)}）
                          {item.trace_id ? (
                            <>
                              {" · "}
                              <Link to={`/traces/${item.trace_id}`}>
                                查看 Trace
                              </Link>
                            </>
                          ) : (
                            " · 无 Trace"
                          )}
                        </li>
                      ))}
                    </ul>
                  </>
                )}
              </Card>
            </Col>
          </Row>
        </>
      ) : (
        <Card style={{ marginTop: 16 }} title="评测进行中">
          <EmptyState
            title={
              task.status === "failed"
                ? "评测失败"
                : task.status === "cancelled"
                  ? "评测已取消"
                  : "报告尚未生成"
            }
            description={
              task.status === "failed"
                ? task.error_message || "请查看逐用例结果与后端日志"
                : task.status === "cancelled"
                  ? "已完成用例的结果仍然保留"
                  : `已处理 ${task.completed_cases}/${task.total_cases} 条用例`
            }
          />
        </Card>
      )}

      <Card
        title="逐用例结果"
        style={{ marginTop: 16 }}
        extra={
          projectId && projectId !== task.project_id ? (
            <span className="muted-inline">
              Trace 属于任务项目，查看前请切换右上角项目
            </span>
          ) : null
        }
      >
        <Table<EvaluationCaseResult>
          rowKey="result_id"
          columns={resultColumns}
          dataSource={results}
          pagination={{ pageSize: 20 }}
          size="small"
          scroll={{ x: 980 }}
          locale={{ emptyText: <EmptyState title="还没有用例结果" /> }}
        />
      </Card>

      <CaseResultDrawer
        open={Boolean(selectedResult)}
        result={selectedResult}
        onClose={() => setSelectedResult(null)}
      />
    </div>
  );
}
