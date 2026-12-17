import { useMemo } from "react";
import { useUrlState } from "../hooks/useUrlState";
import { Button, Input, Select, Space, Table, Tooltip } from "antd";
import { CopyOutlined, ReloadOutlined, SearchOutlined } from "@ant-design/icons";
import { Link, useNavigate } from "react-router-dom";
import { apiGet } from "../api/client";
import { useAsync } from "../hooks/useAsync";
import { useProject } from "../context/ProjectContext";
import {
  EmptyState,
  LoadingSkeleton,
  PageError,
} from "../components/PageState";
import { PageHeader } from "../components/PageHeader";
import { StatusBadge } from "../components/StatusTag";
import { TimeText } from "../components/TimeText";
import { useToast } from "../components/ToastNotification";
import { useI18n } from "../i18n";
import { formatDuration } from "../utils/format";
import type { TraceSummary } from "../types";

function matchesStatus(trace: TraceSummary, status: string): boolean {
  if (status === "all") return true;
  if (status === "failed") return trace.status === "failed" || trace.status === "error";
  return trace.status === status;
}

function isFailed(status: string): boolean {
  return status === "failed" || status === "error";
}

export default function TraceExplorer() {
  const { projectId, apiKey, ready, openSettings } = useProject();
  const { message } = useToast();
  const { t } = useI18n();
  const navigate = useNavigate();
  const { params, update } = useUrlState();
  const statusOptions = useMemo(
    () => [
      { value: "all", label: t("全部状态") },
      { value: "success", label: t("成功") },
      { value: "failed", label: t("失败") },
      { value: "running", label: t("运行中") },
    ],
    [t]
  );
  const search = params.get("q") ?? "";
  const requestedStatus = params.get("status") ?? "all";
  const status = statusOptions.some((item) => item.value === requestedStatus) ? requestedStatus : "all";

  const { data, loading, refreshing, error, reload } = useAsync<TraceSummary[]>(
    () =>
      apiGet<TraceSummary[]>(
        `/traces?project_id=${encodeURIComponent(projectId)}`,
        { "X-API-Key": apiKey }
      ),
    [projectId, apiKey],
    { enabled: ready }
  );

  const traces = useMemo(() => {
    const q = search.trim().toLowerCase();
    return (data ?? []).filter(
      (t) =>
        matchesStatus(t, status) &&
        (q === "" ||
          t.name.toLowerCase().includes(q) ||
          t.trace_id.toLowerCase().includes(q))
    );
  }, [data, search, status]);

  const copyId = async (traceId: string) => {
    try {
      await navigator.clipboard.writeText(traceId);
      message.success(t("已复制 Trace ID"));
    } catch {
      message.error(t("复制失败，请手动选中复制"));
    }
  };

  const columns = [
    {
      title: "Trace ID",
      dataIndex: "trace_id",
      key: "trace_id",
      width: 220,
      render: (v: string) => (
        <div className="id-cell">
          <Link
            to={`/traces/${v}`}
            className="id-cell__text tnum mono"
            title={v}
            onClick={(e) => e.stopPropagation()}
          >
            {v}
          </Link>
          <Tooltip title={t("复制 Trace ID")}>
            <Button
              type="text"
              size="small"
              className="copy-btn"
              icon={<CopyOutlined />}
              aria-label={t("复制 Trace ID {id}", { id: v })}
              onClick={(e) => {
                e.stopPropagation();
                void copyId(v);
              }}
            />
          </Tooltip>
        </div>
      ),
    },
    { title: t("名称"), dataIndex: "name", key: "name", ellipsis: true },
    {
      title: t("状态"),
      dataIndex: "status",
      key: "status",
      width: 100,
      render: (s: string) => <StatusBadge status={s} />,
    },
    {
      title: t("开始时间"),
      dataIndex: "started_at",
      key: "started_at",
      width: 130,
      sorter: (a: TraceSummary, b: TraceSummary) =>
        Date.parse(a.started_at) - Date.parse(b.started_at),
      defaultSortOrder: "descend" as const,
      render: (v: string) => <TimeText value={v} />,
    },
    {
      title: t("耗时"),
      dataIndex: "duration_ms",
      key: "duration_ms",
      width: 110,
      align: "right" as const,
      sorter: (a: TraceSummary, b: TraceSummary) =>
        (a.duration_ms ?? 0) - (b.duration_ms ?? 0),
      render: (v: number | null) => formatDuration(v),
    },
  ];

  if (!ready) {
    return (
      <div>
        <PageHeader
          title={t("Trace 浏览器")}
          description={t("浏览当前项目最近采集的 Trace 与执行状态。")}
        />
        <div className="page-canvas">
          <EmptyState
            title={t("先连接一个项目")}
            description={t("在右上角选择项目并填写 API Key，即可浏览已采集的 Trace。")}
            action={
              <Button type="primary" onClick={openSettings}>
                {t("配置连接")}
              </Button>
            }
          />
        </div>
      </div>
    );
  }

  if (loading && !data) return <LoadingSkeleton preset="table" rows={7} />;

  if (error && !data) {
    const hint = error.includes("401")
      ? t("API Key 与所选项目不匹配，请在右上角重新配置。")
      : error;
    return (
      <div>
        <PageHeader title={t("Trace 浏览器")} />
        <PageError message={hint} onRetry={reload} />
      </div>
    );
  }

  return (
    <div>
      {error && data && <PageError message={error} onRetry={reload} />}
      <PageHeader
        title={t("Trace 浏览器")}
        description={t("点击任意行进入详情，也可用行尾的复制按钮快速取走 Trace ID。")}
        extra={
          <Button icon={<ReloadOutlined />} loading={loading || refreshing} onClick={reload}>
            {t("刷新")}
          </Button>
        }
      />

      <div className="page-canvas">
        <div className="explorer-toolbar">
          <Input
            allowClear
            prefix={<SearchOutlined style={{ color: "var(--at-muted)" }} />}
            placeholder={t("按名称或 Trace ID 搜索")}
            className="explorer-toolbar__search"
            value={search}
            onChange={(e) => update({ q: e.target.value || undefined })}
          />
          <Select
            style={{ width: 140 }}
            value={status}
            onChange={(value) => update({ status: value === "all" ? undefined : value })}
            options={statusOptions}
            aria-label={t("状态筛选")}
          />
          <span className="muted-inline tnum">
            {t("共 {count} 条", { count: traces.length })}
            {data && traces.length !== data.length
              ? ` ${t("（全部 {count} 条）", { count: data.length })}`
              : ""}
          </span>
        </div>

        <Table<TraceSummary>
          rowKey="trace_id"
          className="clickable-table"
          columns={columns}
          dataSource={traces}
          onRow={(record) => ({
            onClick: () => navigate(`/traces/${record.trace_id}`),
          })}
          rowClassName={(record) => (isFailed(record.status) ? "trace-row--failed" : "")}
          pagination={{
            pageSize: 20,
            showSizeChanger: true,
            pageSizeOptions: [20, 50, 100],
            showTotal: (total) => t("共 {total} 条", { total }),
          }}
          size="small"
          scroll={{ x: 720 }}
          locale={{
            emptyText: (
              <EmptyState
                title={data && data.length > 0 ? t("没有匹配的 Trace") : t("还没有 Trace")}
                description={
                  data && data.length > 0
                    ? t("试试清空搜索条件或切换状态筛选。")
                    : t("SDK 采集到数据后会自动出现在这里。")
                }
              />
            ),
          }}
        />
      </div>
    </div>
  );
}
