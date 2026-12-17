import { SoftTag as Tag } from "../components/SoftTag";
import { useEffect, useRef, useState } from "react";
import { useProject } from "../context/ProjectContext";
import {
  Alert,
  Button,
  Card,
  Checkbox,
  Col,
  Empty,
  Input,
  Row,
  Space,
  Spin,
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
import { ReportContent, TraceLinks } from "../components/ReportContent";
import { useToast } from "../components/ToastNotification";
import { useI18n } from "../i18n";
import { formatDateTime } from "../utils/format";
import type { SupervisorResult } from "../types";

const HISTORY_KEY = "agenttrace_diagnose_history";
const HISTORY_LIMIT = 10;

const EXAMPLE_KEYS = [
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

function loadHistory(key: string): HistoryEntry[] {
  try {
    const raw = window.localStorage.getItem(key);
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
  const { projectId, apiKey, ready, openSettings } = useProject();
  const { t } = useI18n();
  const examples = EXAMPLE_KEYS.map((key) => t(key));
  const historyKey = `${HISTORY_KEY}:${projectId}`;
  const requestVersion = useRef(0);
  const { message } = useToast();
  const [query, setQuery] = useState("");
  const [remember, setRemember] = useState(false);
  const [result, setResult] = useState<SupervisorResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [history, setHistory] = useState<HistoryEntry[]>(() => loadHistory(historyKey));

  useEffect(() => {
    requestVersion.current += 1;
    setResult(null);
    setError(null);
    setLoading(false);
    setHistory(loadHistory(historyKey));
  }, [historyKey, apiKey]);

  const run = () => {
    if (loading) return;
    if (!ready) {
      openSettings();
      setError(t("请先选择项目并填写 API Key"));
      return;
    }
    if (!query.trim()) {
      setError(t("请输入诊断问题"));
      return;
    }
    setLoading(true);
    setError(null);
    setResult(null);
    const submitted = query.trim();
    const version = ++requestVersion.current;
    apiPost<SupervisorResult>(`/diagnose?project_id=${encodeURIComponent(projectId)}`,
      { query: submitted, save_verified_memory: remember }, { "X-API-Key": apiKey })
      .then((data) => {
        if (version !== requestVersion.current) return;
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
            window.localStorage.setItem(historyKey, JSON.stringify(next));
          } catch {
            // 存储已满或不可用时只保留本次会话内的记录
          }
          return next;
        });
      })
      .catch((e: unknown) => {
        if (version === requestVersion.current) setError(e instanceof Error ? e.message : String(e));
      })
      .finally(() => {
        if (version === requestVersion.current) setLoading(false);
      });
  };

  const clearHistory = () => {
    setHistory([]);
    try {
      window.localStorage.removeItem(historyKey);
    } catch {
      // 忽略存储异常
    }
    message.success(t("已清空本地诊断记录"));
  };

  const copyReport = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      message.success(t("报告已复制"));
    } catch {
      message.error(t("复制失败，请手动选中复制"));
    }
  };

  const focusSection = (id: string) => {
    const section = document.getElementById(id);
    section?.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
    section?.focus({ preventScroll: true });
  };
  const roles = result ? [...new Set([...result.assigned_roles, ...result.analysis_results.map((item) => item.role)])] : [];

  return (
    <div>
      <PageHeader
        title={t("AI 诊断")}
        description={t("多 Agent 协同分析 Trace、错误与成本；诊断历史仅保存在当前浏览器，不会上传或持久化到服务端。")}
      />

      <section className="page-canvas" aria-label={t("诊断问题")}>
        <div className="diagnose-console">
          <Input.TextArea
            className="console-input"
            rows={4}
            placeholder={t("输入要诊断的问题，例如：分析 trace tr-demo-001 为什么失败")}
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
              {examples.map((example) => (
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
              <Checkbox checked={remember} onChange={(event) => setRemember(event.target.checked)}>
                {t("复核通过后保存为项目记忆")}
              </Checkbox>
              <span className="muted-inline">{t("Ctrl / ⌘ + Enter 提交")}</span>
              <Button
                type="primary"
                icon={<ThunderboltOutlined />}
                loading={loading}
                onClick={run}
              >
                {t("开始诊断")}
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
      </section>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} lg={17}>
          {loading && !result && (
            <Card>
              <div className="diagnose-loading">
                <Spin /> <span className="muted-inline">{t("多 Agent 正在协同分析…")}</span>
              </div>
            </Card>
          )}

          {!loading && !result && (
            <Card>
              <EmptyState
                title={t("还没有诊断结果")}
                description={t("提交问题后，这里会展示调度角色、分角色分析证据链与最终报告。")}
              />
            </Card>
          )}

          {result && (
            <div>
              {result.warnings?.map((warning) => (
                <Alert key={warning} type="warning" showIcon message={warning} style={{ marginBottom: 12 }} />
              ))}
              {result.reflection && (
                <Alert type={result.reflection.verified ? "success" : "warning"} showIcon
                  message={result.reflection.verified ? t("证据复核通过") : t("部分结论仍需核实")}
                  style={{ marginBottom: 12 }} />
              )}
              <section className="diagnosis-pipeline" aria-label={t("Agent 协作调度管线")}>
                <div className="diagnose-meta">
                  <span className="muted-inline">{t("任务类型")}</span>
                  <Tag color="blue">{result.task_type ?? t("未知")}</Tag>
                </div>
                <div className="pipeline-nodes">
                  <span className="pipeline-node pipeline-node--supervisor">Supervisor</span>
                  {roles.map((role) => {
                    const indexes = result.analysis_results.flatMap((item, i) => item.role === role ? [i] : []);
                    const failed = indexes.some((i) => Boolean(result.analysis_results[i].error));
                    return <div className="pipeline-step" key={role}>
                      <ArrowRightOutlined aria-hidden className="muted-inline" />
                      <button type="button" className={`pipeline-node${failed ? " pipeline-node--error" : ""}`}
                        disabled={!indexes.length} onClick={() => focusSection(`diagnosis-analysis-${indexes[0]}`)}>
                        <span>{role}</span><small>{!indexes.length ? t("无分析结果") : failed ? t("分析异常") : t("查看分析")}</small>
                      </button>
                    </div>;
                  })}
                  <ArrowRightOutlined aria-hidden className="muted-inline" />
                  <button type="button" className="pipeline-node" onClick={() => focusSection("diagnosis-report")}>{t("最终报告")}</button>
                </div>
              </section>

              {result.analysis_results.map((analysis, index) => (
                <Card
                  key={`${analysis.role}-${index}`}
                  size="small"
                  className="analysis-card"
                  id={`diagnosis-analysis-${index}`}
                  tabIndex={-1}
                  title={
                    <Space size={8}>
                      <Tag color="geekblue">{analysis.role}</Tag>
                      <span className="muted-inline">{t("角色分析")}</span>
                    </Space>
                  }
                  style={{ marginBottom: 12 }}
                >
                  <div className="analysis-summary"><TraceLinks text={analysis.summary} /></div>
                  {analysis.findings.length > 0 && (
                    <ul className="plain-list">
                      {analysis.findings.map((finding, i) => (
                        <li key={`${finding}-${i}`}><TraceLinks text={finding} /></li>
                      ))}
                    </ul>
                  )}
                  {Object.keys(analysis.data ?? {}).length > 0 && (
                    <JsonViewer label={t("证据链 data")} value={analysis.data} />
                  )}
                  {analysis.error && (
                    <Alert
                      type="error"
                      showIcon
                      message={analysis.error}
                      style={{ marginTop: 12 }}
                    />
                  )}
                </Card>
              ))}

              <Card
                id="diagnosis-report"
                tabIndex={-1}
                size="small"
                title={t("最终报告")}
                extra={
                  <Button
                    size="small"
                    type="text"
                    icon={<CopyOutlined />}
                    onClick={() => copyReport(result.final_report)}
                  >
                    {t("复制报告")}
                  </Button>
                }
              >
                <ReportContent text={result.final_report} />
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
                <span>{t("本地诊断记录")}</span>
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
                  {t("清空")}
                </Button>
              ) : null
            }
          >
            <div className="muted-inline diagnose-history__note">
              {t("仅保存在当前浏览器的 localStorage，最多保留最近 {limit} 条。", {
                limit: HISTORY_LIMIT,
              })}
            </div>
            {history.length === 0 ? (
              <Empty
                image={Empty.PRESENTED_IMAGE_SIMPLE}
                description={t("本次浏览器还没有诊断记录")}
              />
            ) : (
              <div className="diagnose-history">
                {history.map((entry) => (
                  <button
                    type="button"
                    key={entry.id}
                    className="diagnose-history__item"
                    disabled={loading}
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
