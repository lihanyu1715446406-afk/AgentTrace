import { useEffect, useMemo, useState } from "react";
import { areaGradient } from "../utils/echarts";
import { Button, Card, Col, Row, Segmented, Select, Space, Table } from "antd";
import { ReloadOutlined } from "@ant-design/icons";
import { Link, useNavigate } from "react-router-dom";
import { useAsync } from "../hooks/useAsync";
import { apiGet } from "../api/client";
import { EmptyState, PageError, LoadingSkeleton } from "../components/PageState";
import { PageHeader } from "../components/PageHeader";
import { StatCard } from "../components/StatCard";
import { StatusBadge } from "../components/StatusTag";
import { TimeText } from "../components/TimeText";
import { Chart } from "../components/Chart";
import { useChartPalette, type ChartPalette } from "../utils/echarts";
import { useI18n } from "../i18n";
import { formatCost, formatDuration, formatNumber } from "../utils/format";
import type { Overview as OverviewData, RecentTrace } from "../types";

type RangeDays = 7 | 14 | 30;
type RecentFilter = "all" | "failed" | "running";

function isFailed(status: string): boolean {
  return status === "failed" || status === "error";
}

function chartBase(p: ChartPalette) {
  return {
    animationDuration: 400,
    textStyle: { fontFamily: p.font, color: p.text },
    grid: { left: 8, right: 12, top: 34, bottom: 4, containLabel: true },
  };
}

function tooltipStyle(p: ChartPalette) {
  return {
    backgroundColor: p.elevated,
    borderColor: p.border,
    borderWidth: 1,
    textStyle: { color: p.text, fontSize: 12 },
  };
}

export default function Overview() {
  const navigate = useNavigate();
  const palette = useChartPalette();
  const { t, locale } = useI18n();
  const autoRefreshOptions = useMemo(
    () => [
      { value: 0, label: t("关闭") },
      { value: 15, label: t("15 秒") },
      { value: 30, label: t("30 秒") },
      { value: 60, label: t("60 秒") },
    ],
    [t]
  );
  const { data, loading, refreshing, error, reload } = useAsync<OverviewData>(() =>
    apiGet<OverviewData>("/overview")
  );
  const [range, setRange] = useState<RangeDays>(14);
  const [refreshSec, setRefreshSec] = useState(0);
  const [recentFilter, setRecentFilter] = useState<RecentFilter>("all");
  const [lastRefresh, setLastRefresh] = useState<Date | null>(null);

  useEffect(() => {
    if (data) setLastRefresh(new Date());
  }, [data]);

  // 纯前端自动刷新：只重复调用同一个 /overview 接口，不改动契约
  useEffect(() => {
    if (!refreshSec) return;
    const timer = window.setInterval(reload, refreshSec * 1000);
    return () => window.clearInterval(timer);
  }, [refreshSec, reload]);

  const windowDaily = useMemo(
    () => (data?.daily ?? []).slice(-range),
    [data?.daily, range]
  );

  const traceTrend = useMemo(() => {
    const p = palette;
    const labels = windowDaily.map((d) => d.date.slice(5));
    const otherCounts = windowDaily.map((d) =>
      Math.max(d.trace_count - (d.success_count ?? 0) - d.failed_count, 0)
    );
    const hasOther = otherCounts.some((v) => v > 0);
    const series = [
      {
        name: t("成功"),
        type: "bar",
        emphasis: { focus: "series" },
        stack: "traces",
        barMaxWidth: 20,
        data: windowDaily.map((d) => d.success_count ?? 0),
        itemStyle: {
          color: p.good,
          borderColor: p.surface,
          borderWidth: 1,
          borderRadius: [2, 2, 0, 0],
        },
      },
      {
        name: t("失败"),
        type: "bar",
        emphasis: { focus: "series" },
        stack: "traces",
        barMaxWidth: 20,
        data: windowDaily.map((d) => d.failed_count),
        itemStyle: {
          color: p.critical,
          borderColor: p.surface,
          borderWidth: 1,
          borderRadius: [2, 2, 0, 0],
        },
      },
    ];
    if (hasOther) {
      series.push({
        name: t("其他状态"),
        type: "bar",
        emphasis: { focus: "series" },
        stack: "traces",
        barMaxWidth: 20,
        data: otherCounts,
        itemStyle: {
          color: p.other,
          borderColor: p.surface,
          borderWidth: 1,
          borderRadius: [2, 2, 0, 0],
        },
      });
    }
    return {
      ...chartBase(p),
      color: hasOther ? [p.good, p.critical, p.other] : [p.good, p.critical],
      legend: {
        top: 0,
        right: 0,
        itemWidth: 8,
        itemHeight: 8,
        icon: "circle",
        textStyle: { color: p.text, fontSize: 12 },
      },
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        ...tooltipStyle(p),
      },
      xAxis: {
        type: "category",
        data: labels,
        axisTick: { show: false },
        axisLine: { lineStyle: { color: p.axis } },
        axisLabel: {
          color: p.muted,
          fontSize: 11,
          interval: range > 14 ? 2 : 0,
          hideOverlap: true,
        },
      },
      yAxis: {
        type: "value",
        minInterval: 1,
        axisLabel: { color: p.muted, fontSize: 11 },
        splitLine: { lineStyle: { color: p.grid } },
      },
      series,
    };
  }, [palette, windowDaily, range, t]);

  const costTrend = useMemo(() => {
    const p = palette;
    const labels = windowDaily.map((d) => d.date.slice(5));
    const costPoints = windowDaily.filter((d) => Number(d.cost ?? 0) > 0).length;
    return {
      ...chartBase(p),
      grid: { left: 8, right: 12, top: 16, bottom: 4, containLabel: true },
      tooltip: {
        trigger: "axis",
        valueFormatter: (value: unknown) => formatCost(Number(value)),
        ...tooltipStyle(p),
      },
      xAxis: {
        type: "category",
        data: labels,
        axisTick: { show: false },
        axisLine: { lineStyle: { color: p.axis } },
        axisLabel: {
          color: p.muted,
          fontSize: 11,
          interval: range === 7 ? 0 : range === 14 ? 1 : 4,
          hideOverlap: true,
        },
      },
      yAxis: {
        type: "value",
        axisLabel: {
          color: p.muted,
          fontSize: 11,
          formatter: (value: number) => formatCost(value),
        },
        splitLine: { lineStyle: { color: p.grid } },
      },
      series: [
        {
          name: t("成本"),
          type: "line",
          data: windowDaily.map((d) => (d.cost == null ? null : Number(d.cost))),
          showSymbol: costPoints > 0 && costPoints <= 14,
          symbol: "circle",
          symbolSize: 6,
          lineStyle: { color: p.brand, width: 2 },
          itemStyle: { color: p.brand },
          areaStyle: { color: areaGradient(p.brand) },
        },
      ],
    };
  }, [palette, windowDaily, range, t]);

  const modelRows = useMemo(() => {
    if (!data) return [];
    const sorted = [...data.cost_by_model].sort(
      (a, b) => b.total_tokens - a.total_tokens
    );
    const top = sorted.slice(0, 5);
    const rest = sorted.slice(5);
    if (rest.length > 0) {
      top.push({
        model_name: "其他",
        total_tokens: rest.reduce((sum, m) => sum + m.total_tokens, 0),
        estimated_cost: rest.reduce(
          (sum, m) => sum + (Number(m.estimated_cost) || 0),
          0
        ),
      });
    }
    const total = top.reduce((sum, m) => sum + m.total_tokens, 0) || 1;
    return top.map((model, index) => ({
      ...model,
      share: (model.total_tokens / total) * 100,
      color: palette.categorical[index % palette.categorical.length],
    }));
  }, [data, palette]);

  const recentTraces = useMemo(() => {
    const rows = data?.recent_traces ?? [];
    if (recentFilter === "failed") return rows.filter((t) => isFailed(t.status));
    if (recentFilter === "running") return rows.filter((t) => t.status === "running");
    return rows;
  }, [data?.recent_traces, recentFilter]);

  if (loading && !data) return <LoadingSkeleton preset="overview" />;
  if (error && !data) return <PageError message={error} onRetry={reload} />;
  if (!data) return null;

  const failureRate =
    data.total_traces > 0 ? (data.failed_traces / data.total_traces) * 100 : null;
  const failureRateText = failureRate == null ? "-" : failureRate.toFixed(1);
  const costText = formatCost(data.total_cost);
  const dollarIndex = costText.indexOf("$");
  const hasRangeData = windowDaily.some(
    (d) => d.trace_count > 0 || d.token_count > 0 || Number(d.cost ?? 0) > 0
  );
  const rangeCost = windowDaily.reduce(
    (sum, d) => sum + (Number(d.cost) || 0),
    0
  );

  const recentColumns = [
    {
      title: "Trace ID",
      dataIndex: "trace_id",
      key: "trace_id",
      width: 160,
      render: (v: string) => (
        <Link
          to={`/traces/${v}`}
          className="tnum mono"
          title={v}
          onClick={(e) => e.stopPropagation()}
        >
          {v}
        </Link>
      ),
    },
    { title: t("名称"), dataIndex: "name", key: "name", ellipsis: true },
    {
      title: t("状态"),
      dataIndex: "status",
      key: "status",
      width: 86,
      render: (s: string) => <StatusBadge status={s} />,
    },
    {
      title: t("开始时间"),
      dataIndex: "started_at",
      key: "started_at",
      width: 110,
      render: (v: string) => <TimeText value={v} />,
    },
    {
      title: t("耗时"),
      dataIndex: "duration_ms",
      key: "duration_ms",
      width: 90,
      align: "right" as const,
      render: (v: number | null) => formatDuration(v),
    },
  ];

  return (
    <div>
      {error && data && <PageError message={error} onRetry={reload} />}
      <PageHeader
        title={t("运行概况")}
        description={t("总量为全部时间累计，趋势按天聚合；自动刷新仅重复请求同一接口。")}
        extra={
          <Space size={8} wrap>
            <span className="muted-inline tnum">
              {lastRefresh
                ? t("最后刷新 {time}", {
                    time: lastRefresh.toLocaleTimeString(locale, { hour12: false }),
                  })
                : loading
                  ? t("加载中…")
                  : t("尚未刷新")}
            </span>
            <Space size={6}>
              <span className="toolbar-label">{t("自动刷新")}</span>
              <Select
                size="small"
                value={refreshSec}
                onChange={setRefreshSec}
                options={autoRefreshOptions}
                style={{ width: 86 }}
                aria-label={t("自动刷新间隔")}
              />
            </Space>
            <Button
              size="small"
              icon={<ReloadOutlined />}
              loading={loading || refreshing}
              onClick={reload}
            >
              {t("刷新")}
            </Button>
          </Space>
        }
      />

      <Row gutter={[16, 16]}>
        <Col xs={12} sm={8} xl={4}>
          <StatCard title={t("Trace 总数")} value={formatNumber(data.total_traces)} />
        </Col>
        <Col xs={12} sm={8} xl={4}>
          <StatCard
            title={t("失败率")}
            value={failureRateText}
            suffix={failureRate == null ? undefined : "%"}
            tone={data.failed_traces > 0 ? "critical" : "default"}
            hint={t("{failed} / {total} 条失败", {
              failed: formatNumber(data.failed_traces),
              total: formatNumber(data.total_traces),
            })}
          />
        </Col>
        <Col xs={12} sm={8} xl={4}>
          <StatCard title={t("Span 总数")} value={formatNumber(data.total_spans)} />
        </Col>
        <Col xs={12} sm={8} xl={4}>
          <StatCard title={t("项目数")} value={formatNumber(data.total_projects)} />
        </Col>
        <Col xs={12} sm={8} xl={4}>
          <StatCard title={t("Token 总数")} value={formatNumber(data.total_tokens)} />
        </Col>
        <Col xs={12} sm={8} xl={4}>
          <StatCard title={t("总成本")} prefix={dollarIndex >= 0 ? costText.slice(0, dollarIndex + 1) : undefined} value={dollarIndex >= 0 ? costText.slice(dollarIndex + 1) : costText} />
        </Col>
      </Row>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} lg={16}>
          <Card
            title={t("调用量趋势")}
            style={{ height: "100%" }}
            extra={
              <Segmented
                size="small"
                value={range}
                onChange={(v) => setRange(v as RangeDays)}
                options={[
                  { label: t("7 天"), value: 7 },
                  { label: t("14 天"), value: 14 },
                  { label: t("30 天"), value: 30 },
                ]}
              />
            }
          >
            {hasRangeData ? (
              <Chart option={traceTrend} style={{ height: 260 }} notMerge />
            ) : (
              <EmptyState
                title={t("这个时间窗口还没有调用")}
                description={t("切换到更长的窗口，或等 SDK 上报新的 Trace。")}
              />
            )}
            <table className="sr-only">
              <caption>
                {t("近 {range} 天每日调用量、Token 与成本", { range })}
              </caption>
              <thead>
                <tr>
                  <th>{t("日期")}</th>
                  <th>{t("成功")}</th>
                  <th>{t("失败")}</th>
                  <th>{t("其他状态")}</th>
                  <th>Token</th>
                  <th>{t("成本")}</th>
                </tr>
              </thead>
              <tbody>
                {windowDaily.map((day) => (
                  <tr key={day.date}>
                    <td>{day.date}</td>
                    <td>{day.success_count ?? 0}</td>
                    <td>{day.failed_count}</td>
                    <td>
                      {Math.max(
                        day.trace_count -
                          (day.success_count ?? 0) -
                          day.failed_count,
                        0
                      )}
                    </td>
                    <td>{day.token_count}</td>
                    <td>{formatCost(day.cost)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        </Col>
        <Col xs={24} lg={8}>
          <Card
            title={t("成本趋势")}
            style={{ height: "100%" }}
            extra={
              <span className="card-hint">
                {t("近 {range} 天，合计 {cost}", { range, cost: formatCost(rangeCost) })}
              </span>
            }
          >
            {hasRangeData ? (
              <Chart option={costTrend} style={{ height: 260 }} notMerge />
            ) : (
              <EmptyState title={t("暂无成本数据")} />
            )}
          </Card>
        </Col>
      </Row>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} lg={16}>
          <Card
            title={t("最近 Trace")}
            style={{ height: "100%" }}
            extra={
              <Space size={10} wrap>
                <Segmented
                  size="small"
                  value={recentFilter}
                  onChange={(v) => setRecentFilter(v as RecentFilter)}
                  options={[
                    { label: t("全部"), value: "all" },
                    { label: t("仅失败"), value: "failed" },
                    { label: t("运行中"), value: "running" },
                  ]}
                />
                <Link to="/traces">{t("查看全部")}</Link>
              </Space>
            }
          >
            <Table<RecentTrace>
              rowKey="trace_id"
              className="clickable-table"
              columns={recentColumns}
              dataSource={recentTraces}
              pagination={false}
              size="small"
              scroll={{ x: 620, y: 320 }}
              onRow={(record) => ({
                onClick: () => navigate(`/traces/${record.trace_id}`),
              })}
              rowClassName={(record) =>
                isFailed(record.status) ? "trace-row--failed" : ""
              }
              locale={{
                emptyText: (
                  <EmptyState
                    title={
                      recentFilter === "all"
                        ? t("还没有 Trace")
                        : recentFilter === "failed"
                          ? t("最近没有失败的 Trace")
                          : t("最近没有运行中的 Trace")
                    }
                  />
                ),
              }}
            />
          </Card>
        </Col>
        <Col xs={24} lg={8}>
          <Card
            title={t("模型用量")}
            style={{ height: "100%" }}
            extra={<span className="card-hint">{t("按 Token 占比")}</span>}
          >
            {modelRows.length === 0 ? (
              <EmptyState
                title={t("还没有模型用量")}
                description={t("接入模型调用后，这里会显示 Token 占比。")}
              />
            ) : (
              <div className="model-list">
                {modelRows.map((model) => (
                  <div className="model-row" key={model.model_name}>
                    <div className="model-row__head">
                      <span className="model-row__name">
                        <span
                          className="model-row__dot"
                          style={{ background: model.color }}
                          aria-hidden
                        />
                        {model.model_name === "其他" ? t("其他") : model.model_name}
                      </span>
                      <span className="model-row__cost">
                        {formatCost(model.estimated_cost)}
                      </span>
                    </div>
                    <div
                      className="model-row__track"
                      role="img"
                      aria-label={t("{name} 占 {share}%", {
                        name: model.model_name === "其他" ? t("其他") : model.model_name,
                        share: model.share.toFixed(0),
                      })}
                    >
                      <span
                        className="model-row__fill"
                        style={{
                          width: `${model.share}%`,
                          background: model.color,
                        }}
                      />
                    </div>
                    <div className="model-row__meta">
                      {t("{tokens} tokens，占 {share}%", {
                        tokens: formatNumber(model.total_tokens),
                        share: model.share.toFixed(0),
                      })}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </Col>
      </Row>
    </div>
  );
}
