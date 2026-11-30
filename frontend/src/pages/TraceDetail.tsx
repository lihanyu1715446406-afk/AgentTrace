import { useEffect, useState } from "react";
import {
  Alert,
  Button,
  Card,
  Descriptions,
  Segmented,
  Space,
  Table,
  Tag,
} from "antd";
import { ArrowLeftOutlined } from "@ant-design/icons";
import { useNavigate, useParams } from "react-router-dom";
import { apiGet } from "../api/client";
import { useAsync } from "../hooks/useAsync";
import { useProject } from "../context/ProjectContext";
import {
  EmptyState,
  LoadingSkeleton,
  PageError,
} from "../components/PageState";
import { StatusBadge } from "../components/StatusTag";
import { TimeText } from "../components/TimeText";
import { JsonViewer } from "../components/JsonBlock";
import { DetailDrawer } from "../components/DetailDrawer";
import { TraceWaterfall } from "../components/TraceWaterfall";
import {
  formatCost,
  formatDateTime,
  formatDuration,
  formatNumber,
} from "../utils/format";
import type { SpanDetail, TokenUsage, TraceDetailResponse } from "../types";

type ViewMode = "waterfall" | "table";

function hasError(value: unknown): boolean {
  return value !== null && value !== undefined && value !== "";
}

function SpanDetailPanel({ span }: { span: SpanDetail }) {
  return (
    <div>
      {hasError(span.error) && (
        <Alert
          type="error"
          showIcon
          message="该 Span 记录了错误信息"
          description="错误详情见下方 Error 字段，可复制给排查方。"
          style={{ marginBottom: 16 }}
        />
      )}

      <Descriptions column={1} size="small" bordered>
        <Descriptions.Item label="Span ID">
          <span className="mono tnum">{span.span_id}</span>
        </Descriptions.Item>
        <Descriptions.Item label="父 Span">
          {span.parent_span_id ? (
            <span className="mono tnum">{span.parent_span_id}</span>
          ) : (
            "根 Span"
          )}
        </Descriptions.Item>
        <Descriptions.Item label="类型">
          <Tag>{span.span_type}</Tag>
        </Descriptions.Item>
        <Descriptions.Item label="状态">
          <StatusBadge status={span.status} />
        </Descriptions.Item>
        <Descriptions.Item label="开始时间">
          {formatDateTime(span.started_at)}
        </Descriptions.Item>
        <Descriptions.Item label="结束时间">
          {formatDateTime(span.ended_at)}
        </Descriptions.Item>
        <Descriptions.Item label="耗时">
          {formatDuration(span.duration_ms)}
        </Descriptions.Item>
      </Descriptions>

      <JsonViewer label="Input" value={span.input} />
      <JsonViewer label="Output" value={span.output} />
      <JsonViewer label="Error" value={span.error} />
    </div>
  );
}

export default function TraceDetail() {
  const { traceId = "" } = useParams();
  const navigate = useNavigate();
  const { projectId, apiKey, ready, openSettings } = useProject();
  const [view, setView] = useState<ViewMode>("waterfall");
  const [selectedSpan, setSelectedSpan] = useState<SpanDetail | null>(null);

  // 切换 Trace / 项目时关闭 Span 抽屉，避免展示过期数据。
  useEffect(() => {
    setSelectedSpan(null);
  }, [traceId, projectId]);

  const { data, loading, error, reload } = useAsync<TraceDetailResponse>(
    () =>
      apiGet<TraceDetailResponse>(
        `/traces/${traceId}?project_id=${encodeURIComponent(projectId)}`,
        { "X-API-Key": apiKey }
      ),
    [traceId, projectId, apiKey],
    { enabled: ready && Boolean(traceId) }
  );

  if (!ready) {
    return (
      <Card>
        <EmptyState
          title="需要项目 API Key"
          description="在右上角选择项目并填写 API Key 后，才能读取 Trace 详情。"
          action={
            <Button type="primary" onClick={openSettings}>
              配置连接
            </Button>
          }
        />
      </Card>
    );
  }

  if (loading && !data) return <LoadingSkeleton preset="detail" rows={8} />;

  if (error) {
    return <PageError message={error} onRetry={reload} />;
  }

  if (!data) return null;

  const { trace, spans, token_usages: usages, cost } = data;
  const metadataEntries = trace.metadata ? Object.entries(trace.metadata) : [];
  // token_usages 没有独立主键，生成稳定的行 key，避免使用已废弃的 rowKey index 参数。
  const usageRows = usages.map((u, index) => ({
    ...u,
    __key: `${u.model_name}-${index}`,
  }));

  const spanColumns = [
    {
      title: "Span ID",
      dataIndex: "span_id",
      key: "span_id",
      width: 160,
      render: (v: string) => <span className="mono tnum">{v}</span>,
    },
    {
      title: "父 Span",
      dataIndex: "parent_span_id",
      key: "parent_span_id",
      width: 160,
      ellipsis: true,
      render: (v: string | null) =>
        v ? <span className="mono tnum">{v}</span> : "-",
    },
    { title: "名称", dataIndex: "name", key: "name", ellipsis: true },
    {
      title: "类型",
      dataIndex: "span_type",
      key: "span_type",
      width: 100,
      render: (v: string) => <Tag>{v}</Tag>,
    },
    {
      title: "状态",
      dataIndex: "status",
      key: "status",
      width: 90,
      render: (s: string) => <StatusBadge status={s} />,
    },
    {
      title: "开始时间",
      dataIndex: "started_at",
      key: "started_at",
      width: 130,
      render: (v: string) => <TimeText value={v} />,
    },
    {
      title: "耗时",
      dataIndex: "duration_ms",
      key: "duration_ms",
      width: 100,
      align: "right" as const,
      render: (v: number | null) => formatDuration(v),
    },
  ];

  const usageColumns = [
    { title: "模型", dataIndex: "model_name", key: "model_name" },
    {
      title: "Prompt Tokens",
      dataIndex: "prompt_tokens",
      key: "prompt_tokens",
      align: "right" as const,
      render: (v: number) => formatNumber(v),
    },
    {
      title: "Completion Tokens",
      dataIndex: "completion_tokens",
      key: "completion_tokens",
      align: "right" as const,
      render: (v: number) => formatNumber(v),
    },
    {
      title: "总 Tokens",
      dataIndex: "total_tokens",
      key: "total_tokens",
      align: "right" as const,
      render: (v: number) => formatNumber(v),
    },
    {
      title: "成本",
      dataIndex: "estimated_cost",
      key: "estimated_cost",
      align: "right" as const,
      render: (v: number | string | null) => formatCost(v),
    },
  ];

  return (
    <>
      <Space direction="vertical" size={16} style={{ width: "100%" }}>
        <Card>
          <div className="trace-head">
            <div className="trace-head__main">
              <Button
                size="small"
                type="text"
                icon={<ArrowLeftOutlined />}
                onClick={() => navigate("/traces")}
              >
                返回
              </Button>
              <span className="trace-head__name">{trace.name}</span>
              <StatusBadge status={trace.status} />
            </div>
            <span className="trace-head__id mono tnum">{trace.trace_id}</span>
          </div>

          <Descriptions column={{ xs: 1, sm: 2, lg: 3 }} size="small" bordered>
            <Descriptions.Item label="开始时间">
              {formatDateTime(trace.started_at)}
            </Descriptions.Item>
            <Descriptions.Item label="结束时间">
              {formatDateTime(trace.ended_at)}
            </Descriptions.Item>
            <Descriptions.Item label="耗时">
              {formatDuration(trace.duration_ms)}
            </Descriptions.Item>
            <Descriptions.Item label="Span 数">
              {formatNumber(spans.length)}
            </Descriptions.Item>
            {metadataEntries.length > 0 && (
              <Descriptions.Item label="Metadata" span="filled">
                <Space size={[4, 4]} wrap>
                  {metadataEntries.map(([key, value]) => (
                    <Tag key={key}>
                      {key}: {String(value)}
                    </Tag>
                  ))}
                </Space>
              </Descriptions.Item>
            )}
          </Descriptions>

          <div className="detail-stats" style={{ marginTop: 16 }}>
            <div className="detail-stat">
              <div className="detail-stat__label">Prompt Tokens</div>
              <div className="detail-stat__value">
                {formatNumber(cost.total_prompt_tokens)}
              </div>
            </div>
            <div className="detail-stat">
              <div className="detail-stat__label">Completion Tokens</div>
              <div className="detail-stat__value">
                {formatNumber(cost.total_completion_tokens)}
              </div>
            </div>
            <div className="detail-stat">
              <div className="detail-stat__label">总 Tokens</div>
              <div className="detail-stat__value">
                {formatNumber(cost.total_tokens)}
              </div>
            </div>
            <div className="detail-stat">
              <div className="detail-stat__label">总成本</div>
              <div className="detail-stat__value">{formatCost(cost.total_cost)}</div>
            </div>
          </div>
        </Card>

        <Card
          title={view === "waterfall" ? "调用瀑布图" : "Span 列表"}
          extra={
            <Segmented
              size="small"
              value={view}
              onChange={(v) => setView(v as ViewMode)}
              options={[
                { label: "瀑布图", value: "waterfall" },
                { label: "表格", value: "table" },
              ]}
            />
          }
        >
          {spans.length === 0 ? (
            <EmptyState title="这条 Trace 还没有 Span" />
          ) : view === "waterfall" ? (
            <TraceWaterfall
              spans={spans}
              traceStartedAt={trace.started_at}
              onSelect={setSelectedSpan}
              selectedId={selectedSpan?.span_id}
            />
          ) : (
            <Table<SpanDetail>
              rowKey="span_id"
              columns={spanColumns}
              dataSource={spans}
              pagination={false}
              size="small"
              scroll={{ x: 760 }}
              expandable={{
                expandedRowRender: (span) => (
                  <div>
                    <JsonViewer label="Input" value={span.input} />
                    <JsonViewer label="Output" value={span.output} />
                    <JsonViewer label="Error" value={span.error} />
                  </div>
                ),
              }}
            />
          )}
        </Card>

        <Card title="Token 用量">
          <Table<TokenUsage & { __key: string }>
            rowKey="__key"
            columns={usageColumns}
            dataSource={usageRows}
            pagination={false}
            size="small"
            scroll={{ x: 560 }}
            locale={{ emptyText: <EmptyState title="这条 Trace 没有 Token 记录" /> }}
          />
        </Card>
      </Space>

      <DetailDrawer
        open={Boolean(selectedSpan)}
        onClose={() => setSelectedSpan(null)}
        title={selectedSpan ? selectedSpan.name : "Span 详情"}
        subtitle={
          selectedSpan
            ? `${selectedSpan.span_id}${
                selectedSpan.parent_span_id
                  ? ` · 父 ${selectedSpan.parent_span_id}`
                  : " · 根 Span"
              }`
            : undefined
        }
        status={selectedSpan ? <StatusBadge status={selectedSpan.status} /> : undefined}
      >
        {selectedSpan && <SpanDetailPanel span={selectedSpan} />}
      </DetailDrawer>
    </>
  );
}
