import { useState } from "react";
import {
  Alert,
  Button,
  Card,
  Col,
  Empty,
  Input,
  Row,
  Space,
  Spin,
  Tag,
} from "antd";
import {
  ArrowRightOutlined,
  ClearOutlined,
  CopyOutlined,
  HistoryOutlined,
  ThunderboltOutlined,
} from "@ant-design/icons";
import { apiPost } from "../api/client";
import { EmptyState } from "../components/PageState";
import { PageHeader } from "../components/PageHeader";
import { JsonViewer } from "../components/JsonBlock";
import { useToast } from "../components/ToastNotification";
import { formatDateTime } from "../utils/format";
import type { SupervisorResult } from "../types";

const HISTORY_KEY = "agenttrace_diagnose_history";
const HISTORY_LIMIT = 10;

const EXAMPLES = [
  "分析 trace tr-demo-001 为什么失败",
  "最近 7 天成本最高的模型是谁，主要花在哪里",
  "总结最近失败 Trace 的共同原因并给出优化建议",
];

interface HistoryEntry {
  id: string;
  timestamp: string;
  query: string;
  result: SupervisorResult;
}

function loadHistory(): HistoryEntry[] {
  try {
    const raw = window.localStorage.getItem(HISTORY_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return [];
    return parsed
      .filter((item): item is HistoryEntry =>
        Boolean(item && typeof item === "object" && "result" in item)
      )
      .slice(0, HISTORY_LIMIT);
  } catch {
    return [];
  }
}

function makeId(): string {
  try {
    return crypto.randomUUID();
  } catch {
    return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
  }
}

export default function Diagnose() {
  const { message } = useToast();
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<SupervisorResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [history, setHistory] = useState<HistoryEntry[]>(loadHistory);

  const run = () => {
    if (!query.trim()) {
      setError("请输入诊断问题");
      return;
    }
    setLoading(true);
    setError(null);
    setResult(null);
    const submitted = query.trim();
    apiPost<SupervisorResult>("/diagnose", { query: submitted })
      .then((data) => {
        setResult(data);
        // 仅保存在当前浏览器，明确标注为本地会话记录
        const entry: HistoryEntry = {
          id: makeId(),
          timestamp: new Date().toISOString(),
          query: submitted,
          result: data,
        };
        setHistory((prev) => {
          const next = [entry, ...prev.filter((item) => item.query !== submitted)].slice(
            0,
            HISTORY_LIMIT
          );
          try {
            window.localStorage.setItem(HISTORY_KEY, JSON.stringify(next));
          } catch {
            // 存储已满或不可用时只保留本次会话内的记录
          }
          return next;
        });
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : String(e)))
      .finally(() => setLoading(false));
  };

  const clearHistory = () => {
    setHistory([]);
    try {
      window.localStorage.removeItem(HISTORY_KEY);
    } catch {
      // 忽略存储异常
    }
    message.success("已清空本地诊断记录");
  };

  const copyReport = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      message.success("报告已复制");
    } catch {
      message.error("复制失败，请手动选中复制");
    }
  };

  return (
    <div>
      <PageHeader
        title="AI 诊断"
        description="多 Agent 协同分析 Trace、错误与成本；诊断历史仅保存在当前浏览器，不会上传或持久化到服务端。"
      />

      <Card>
        <div className="diagnose-console">
          <Input.TextArea
            className="console-input"
            rows={4}
            placeholder="输入要诊断的问题，例如：分析 trace tr-demo-001 为什么失败"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
                e.preventDefault();
                run();
              }
            }}
          />
          <div className="diagnose-console__foot">
            <div className="diagnose-examples">
              {EXAMPLES.map((example) => (
                <button
                  type="button"
                  key={example}
                  className="diagnose-example"
                  onClick={() => setQuery(example)}
                >
                  {example}
                </button>
              ))}
            </div>
            <div className="diagnose-console__actions">
              <span className="muted-inline">Ctrl / ⌘ + Enter 提交</span>
              <Button
                type="primary"
                icon={<ThunderboltOutlined />}
                loading={loading}
                onClick={run}
              >
                开始诊断
              </Button>
            </div>
          </div>
        </div>
        {error && (
          <Alert
            type="error"
            showIcon
            message={error}
            closable
            onClose={() => setError(null)}
            style={{ marginTop: 12 }}
          />
        )}
      </Card>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} lg={17}>
          {loading && !result && (
            <Card>
              <div className="diagnose-loading">
                <Spin /> <span className="muted-inline">多 Agent 正在协同分析…</span>
              </div>
            </Card>
          )}

          {!loading && !result && (
            <Card>
              <EmptyState
                title="还没有诊断结果"
                description="提交问题后，这里会展示调度角色、分角色分析证据链与最终报告。"
              />
            </Card>
          )}

          {result && (
            <div>
              <Card size="small" style={{ marginBottom: 12 }}>
                <div className="diagnose-meta">
                  <span className="muted-inline">任务类型</span>
                  <Tag color="blue">{result.task_type ?? "未知"}</Tag>
                  <span className="muted-inline">调度角色</span>
                  <span className="role-chain">
                    {result.assigned_roles.length === 0 ? (
                      <span className="muted-inline">无</span>
                    ) : (
                      result.assigned_roles.map((role, index) => (
                        <span className="role-chain__item" key={`${role}-${index}`}>
                          {index > 0 && (
                            <ArrowRightOutlined className="role-chain__arrow" aria-hidden />
                          )}
                          <Tag>{role}</Tag>
                        </span>
                      ))
                    )}
                  </span>
                </div>
              </Card>

              {result.analysis_results.map((analysis, index) => (
                <Card
                  key={`${analysis.role}-${index}`}
                  size="small"
                  className="analysis-card"
                  title={
                    <Space size={8}>
                      <Tag color="geekblue">{analysis.role}</Tag>
                      <span className="muted-inline">角色分析</span>
                    </Space>
                  }
                  style={{ marginBottom: 12 }}
                >
                  <div className="analysis-summary">{analysis.summary}</div>
                  {analysis.findings.length > 0 && (
                    <ul className="plain-list">
                      {analysis.findings.map((finding, i) => (
                        <li key={`${finding}-${i}`}>{finding}</li>
                      ))}
                    </ul>
                  )}
                  {Object.keys(analysis.data ?? {}).length > 0 && (
                    <JsonViewer label="证据链 data" value={analysis.data} />
                  )}
                  {analysis.error && (
                    <Alert
                      type="warning"
                      showIcon
                      message={analysis.error}
                      style={{ marginTop: 12 }}
                    />
                  )}
                </Card>
              ))}

              <Card
                size="small"
                title="最终报告"
                extra={
                  <Button
                    size="small"
                    type="text"
                    icon={<CopyOutlined />}
                    onClick={() => copyReport(result.final_report)}
                  >
                    复制报告
                  </Button>
                }
              >
                <div className="report-body">{result.final_report}</div>
              </Card>
            </div>
          )}
        </Col>

        <Col xs={24} lg={7}>
          <Card
            size="small"
            title={
              <Space size={6}>
                <HistoryOutlined />
                <span>本地诊断记录</span>
              </Space>
            }
            extra={
              history.length > 0 ? (
                <Button
                  size="small"
                  type="text"
                  icon={<ClearOutlined />}
                  onClick={clearHistory}
                >
                  清空
                </Button>
              ) : null
            }
          >
            <div className="muted-inline diagnose-history__note">
              仅保存在当前浏览器的 localStorage，最多保留最近 {HISTORY_LIMIT} 条。
            </div>
            {history.length === 0 ? (
              <Empty
                image={Empty.PRESENTED_IMAGE_SIMPLE}
                description="本次浏览器还没有诊断记录"
              />
            ) : (
              <div className="diagnose-history">
                {history.map((entry) => (
                  <button
                    type="button"
                    key={entry.id}
                    className="diagnose-history__item"
                    onClick={() => {
                      setQuery(entry.query);
                      setResult(entry.result);
                      setError(null);
                    }}
                  >
                    <span className="diagnose-history__query">{entry.query}</span>
                    <span className="diagnose-history__time tnum">
                      {formatDateTime(entry.timestamp)}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </Card>
        </Col>
      </Row>
    </div>
  );
}
