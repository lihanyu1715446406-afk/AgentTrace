import { SoftTag as Tag } from "../../../components/SoftTag";
import {
  Alert,
  Descriptions,
  Empty,
  Space,
  Table,
  Tabs,
  Tooltip,
} from "antd";
import { Link } from "react-router-dom";
import { JsonViewer } from "../../../components/JsonBlock";
import { StatusBadge } from "../../../components/StatusTag";
import { DetailDrawer } from "../../../components/DetailDrawer";
import { formatCost, formatDateTime, formatDuration } from "../../../utils/format";
import type {
  EvaluationCaseResult,
  JudgeScore,
  MetricScore,
} from "../../../types/evaluation";
import { formatScore, scoreColor } from "../charts";
import { DimensionProgress } from "./DimensionProgress";

function JudgeScoreItem({ label, value }: { label: string; value: JudgeScore }) {
  return (
    <div className="judge-score">
      <div className="judge-score__head">
        <span>{label}</span>
        <Tag color="blue">
          {formatScore(value.score)} · 置信度 {value.confidence.toFixed(2)}
        </Tag>
      </div>
      <div className="judge-score__reason">{value.reason || "无理由"}</div>
      {value.evidence && (
        <div className="judge-score__evidence">证据：{value.evidence}</div>
      )}
    </div>
  );
}

export function CaseResultDrawer({
  open,
  result,
  onClose,
}: {
  open: boolean;
  result: EvaluationCaseResult | null;
  onClose: () => void;
}) {
  const verdict = result?.judge?.verdict ?? null;
  const judgeScores: Array<[string, JudgeScore]> = [];
  if (verdict?.correctness) judgeScores.push(["答案正确性", verdict.correctness]);
  if (verdict?.completeness) judgeScores.push(["答案完整度", verdict.completeness]);
  if (verdict?.plan_reasonableness) {
    judgeScores.push(["计划合理性", verdict.plan_reasonableness]);
  }
  if (verdict?.context_relevance) {
    judgeScores.push(["上下文相关性", verdict.context_relevance]);
  }
  if (verdict?.answer_faithfulness) {
    judgeScores.push(["答案忠实度", verdict.answer_faithfulness]);
  }

  const metricColumns = [
    { title: "指标", dataIndex: "label", key: "label" },
    {
      title: "维度",
      dataIndex: "dimension",
      key: "dimension",
      width: 130,
    },
    {
      title: "得分",
      dataIndex: "score",
      key: "score",
      width: 80,
      align: "right" as const,
      render: (value: number | null) => (
        <strong style={{ color: scoreColor(value) }}>{formatScore(value)}</strong>
      ),
    },
    {
      title: "说明",
      key: "reason",
      render: (_: unknown, record: MetricScore) =>
        record.reason ? (
          <Tooltip title={record.reason}>
            <span className="muted-inline">{record.reason}</span>
          </Tooltip>
        ) : (
          <span className="muted-inline">有证据</span>
        ),
    },
  ];

  const toolColumns = [
    { title: "工具", dataIndex: "tool_name", key: "tool_name", width: 140 },
    {
      title: "参数",
      dataIndex: "args",
      key: "args",
      render: (value: unknown) => (
        <code className="inline-code">{JSON.stringify(value)}</code>
      ),
    },
    {
      title: "结果",
      key: "ok",
      width: 90,
      render: (_: unknown, record: { ok: boolean }) => (
        <Tag color={record.ok ? "green" : "red"}>{record.ok ? "成功" : "失败"}</Tag>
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
      title: "错误/输出",
      key: "output",
      render: (_: unknown, record: { error?: string | null; output?: string | null }) => (
        <span className="muted-inline">{record.error || record.output || "-"}</span>
      ),
    },
  ];

  const attemptColumns = [
    { title: "尝试", dataIndex: "attempt", key: "attempt", width: 70 },
    { title: "状态", dataIndex: "status", key: "status", width: 100 },
    {
      title: "耗时",
      dataIndex: "duration_ms",
      key: "duration_ms",
      width: 100,
      align: "right" as const,
      render: (value: number) => formatDuration(value),
    },
    {
      title: "错误",
      dataIndex: "error",
      key: "error",
      render: (value: string | undefined) => value || "-",
    },
  ];

  return (
    <DetailDrawer
      open={open}
      onClose={onClose}
      width="min(820px, 100vw)"
      title={result ? `用例 · ${result.case_id}` : "用例详情"}
      subtitle={result ? `结果 ID ${result.result_id}` : undefined}
      status={
        result ? (
          <Space size={6}>
            <StatusBadge status={result.status} />
            {result.passed != null && (
              <Tag color={result.passed ? "green" : "red"}>
                {result.passed ? "通过" : "未通过"}
              </Tag>
            )}
          </Space>
        ) : undefined
      }
    >
      {!result ? null : (
        <Tabs
          items={[
            {
              key: "overview",
              label: "概览",
              children: (
                <div>
                  <Descriptions size="small" className="meta-strip" column={1}>
                    <Descriptions.Item label="Trace">
                      {result.trace_id ? (
                        <Link to={`/traces/${result.trace_id}`}>
                          {result.trace_id}
                        </Link>
                      ) : (
                        "未写入 Trace"
                      )}
                    </Descriptions.Item>
                    <Descriptions.Item label="输入">
                      <span style={{ whiteSpace: "pre-wrap" }}>
                        {result.input_snapshot.query || "-"}
                      </span>
                    </Descriptions.Item>
                    <Descriptions.Item label="期望输出">
                      {result.input_snapshot.expected_output ||
                        result.input_snapshot.golden_answer ||
                        "-"}
                    </Descriptions.Item>
                    <Descriptions.Item label="实际任务类型">
                      {result.actual_task_type || "-"}
                    </Descriptions.Item>
                    <Descriptions.Item label="耗时">
                      {formatDuration(result.duration_ms)}
                      {result.retry_count > 0
                        ? `（重试 ${result.retry_count} 次）`
                        : ""}
                    </Descriptions.Item>
                    <Descriptions.Item label="Token / 成本">
                      {result.usage.total_tokens ?? 0} tokens ·{" "}
                      {formatCost(result.usage.total_cost ?? null)}
                    </Descriptions.Item>
                    <Descriptions.Item label="开始 / 结束">
                      {formatDateTime(result.started_at)} /{" "}
                      {formatDateTime(result.completed_at)}
                    </Descriptions.Item>
                  </Descriptions>
                  {result.error_message && (
                    <Alert
                      type="error"
                      showIcon
                      message={result.error_message}
                      style={{ marginTop: 12 }}
                    />
                  )}
                  {result.failure_reasons.length > 0 && (
                    <Alert
                      type="warning"
                      showIcon
                      message="失败原因"
                      description={
                        <ul className="plain-list">
                          {result.failure_reasons.map((reason) => (
                            <li key={reason}>{reason}</li>
                          ))}
                        </ul>
                      }
                      style={{ marginTop: 12 }}
                    />
                  )}
                  <div className="section-title">实际输出</div>
                  <pre className="output-pre">
                    {result.actual_output || "（空）"}
                  </pre>

                  <div className="section-title">评分与取证</div>
                  {result.judge?.error && (
                    <Alert
                      type="warning"
                      showIcon
                      message="LLM 评审未完成，相关指标按 N/A 处理"
                      description={result.judge.error}
                      style={{ marginBottom: 12 }}
                    />
                  )}
                  {verdict ? (
                    <div>
                      <Space wrap style={{ marginBottom: 8 }}>
                        <Tag color={verdict.overall_pass ? "green" : "red"}>
                          评审结论：{verdict.overall_pass ? "通过" : "未通过"}
                        </Tag>
                        {Object.entries(verdict.not_applicable_reasons).map(
                          ([key, reason]) => (
                            <Tag key={key}>
                              {key}：{reason}
                            </Tag>
                          )
                        )}
                      </Space>
                      {judgeScores.length === 0 ? (
                        <Empty description="评审模型未给出语义评分" />
                      ) : (
                        judgeScores.map(([label, score]) => (
                          <JudgeScoreItem key={label} label={label} value={score} />
                        ))
                      )}
                      {verdict.failure_reasons.length > 0 && (
                        <Alert
                          type="warning"
                          showIcon
                          message="评审失败原因"
                          description={verdict.failure_reasons.join("；")}
                          style={{ marginTop: 12 }}
                        />
                      )}
                      {verdict.suggestions.length > 0 && (
                        <Alert
                          type="info"
                          showIcon
                          message="评审建议"
                          description={verdict.suggestions.join("；")}
                          style={{ marginTop: 12 }}
                        />
                      )}
                    </div>
                  ) : (
                    <Empty description="没有评审结论（可能未启用或评审失败）" />
                  )}
                </div>
              ),
            },
            {
              key: "metrics",
              label: "指标",
              children: (
                <div>
                  <DimensionProgress dimensions={result.dimensions} />
                  <Table<MetricScore>
                    rowKey="key"
                    columns={metricColumns}
                    dataSource={Object.values(result.metrics)}
                    pagination={false}
                    size="small"
                    style={{ marginTop: 16 }}
                  />
                </div>
              ),
            },
            {
              key: "tools",
              label: "工具调用",
              children: result.tool_calls.length ? (
                <Table
                  rowKey={(record) =>
                    `${record.tool_name}-${JSON.stringify(record.args)}-${
                      record.duration_ms ?? 0
                    }`
                  }
                  columns={toolColumns}
                  dataSource={result.tool_calls}
                  pagination={false}
                  size="small"
                  scroll={{ x: 700 }}
                />
              ) : (
                <Empty description="本次执行没有工具调用" />
              ),
            },
            {
              key: "plan",
              label: "计划与重试",
              children: (
                <div>
                  <div className="section-title">计划步骤</div>
                  <JsonViewer label="Plan" value={result.plan} />
                  <JsonViewer label="Executed Steps" value={result.executed_steps} />
                  <div className="section-title">尝试记录</div>
                  {result.usage.attempts?.length ? (
                    <Table
                      rowKey="attempt"
                      columns={attemptColumns}
                      dataSource={result.usage.attempts}
                      pagination={false}
                      size="small"
                    />
                  ) : (
                    <Empty description="没有尝试记录" />
                  )}
                </div>
              ),
            },
            {
              key: "evidence",
              label: "检索证据",
              children: (
                <div>
                  <JsonViewer label="Knowledge Hits" value={result.knowledge_hits} />
                  <JsonViewer label="Memory Hits" value={result.memory_hits} />
                  <JsonViewer label="Input Snapshot" value={result.input_snapshot} />
                </div>
              ),
            },
          ]}
        />
      )}
    </DetailDrawer>
  );
}
