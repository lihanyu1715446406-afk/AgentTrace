import { useEffect, useMemo, useRef, useState } from "react";
import { Button, Tooltip } from "antd";
import {
  DownOutlined,
  ExpandAltOutlined,
  RightOutlined,
  ShrinkOutlined,
} from "@ant-design/icons";
import type { SpanDetail } from "../types";
import { formatDuration, formatOffset } from "../utils/format";
import { useI18n } from "../i18n";

interface TypeMeta {
  label: string;
  color: string;
}

// 只有 llm / tool / retrieval 使用独立色相（已通过全配对 CVD 校验）；
// 其余类型统一中性灰，靠行内文字标签区分，避免硬凑第四个颜色。
const TYPE_META: Record<string, TypeMeta> = {
  llm: { label: "LLM", color: "var(--at-series-llm)" },
  tool: { label: "Tool", color: "var(--at-series-tool)" },
  retrieval: { label: "Retrieval", color: "var(--at-series-retrieval)" },
  chain: { label: "Chain", color: "var(--at-series-other)" },
  agent: { label: "Agent", color: "var(--at-series-other)" },
  memory: { label: "Memory", color: "var(--at-series-other)" },
};

function metaOf(spanType: string): TypeMeta {
  return TYPE_META[spanType] ?? {
    label: spanType || "span",
    color: "var(--at-series-other)",
  };
}

function startMs(span: SpanDetail): number | null {
  const t = Date.parse(span.started_at);
  return Number.isNaN(t) ? null : t;
}

function durationMs(span: SpanDetail): number {
  if (typeof span.duration_ms === "number" && Number.isFinite(span.duration_ms)) {
    return Math.max(span.duration_ms, 0);
  }
  const start = startMs(span);
  const end = span.ended_at ? Date.parse(span.ended_at) : NaN;
  return start != null && Number.isFinite(end) ? Math.max(end - start, 0) : 0;
}

interface TreeNode {
  span: SpanDetail;
  children: TreeNode[];
  start: number;
  duration: number;
}

interface Row {
  node: TreeNode;
  depth: number;
}

/** 按 parent_span_id 建树；父子缺失或出现环时仍把 span 提升为根，保证不丢数据 */
function buildForest(spans: SpanDetail[], origin: number): TreeNode[] {
  const nodes = new Map<string, TreeNode>();
  for (const span of spans) {
    nodes.set(span.span_id, {
      span,
      children: [],
      start: startMs(span) ?? origin,
      duration: durationMs(span),
    });
  }

  const roots: TreeNode[] = [];
  for (const span of spans) {
    const node = nodes.get(span.span_id);
    if (!node) continue;
    const parent =
      span.parent_span_id && span.parent_span_id !== span.span_id
        ? nodes.get(span.parent_span_id)
        : undefined;
    if (parent) parent.children.push(node);
    else roots.push(node);
  }

  const reachable = new Set<string>();
  const mark = (list: TreeNode[]) => {
    for (const node of list) {
      if (reachable.has(node.span.span_id)) continue;
      reachable.add(node.span.span_id);
      mark(node.children);
    }
  };
  mark(roots);
  for (const span of spans) {
    if (reachable.has(span.span_id)) continue;
    const node = nodes.get(span.span_id);
    if (!node) continue;
    roots.push(node);
    mark([node]);
  }

  const sorted = new Set<string>();
  const sortRec = (list: TreeNode[]) => {
    list.sort(
      (a, b) =>
        a.start - b.start || b.duration - a.duration
    );
    for (const node of list) {
      if (sorted.has(node.span.span_id)) continue;
      sorted.add(node.span.span_id);
      sortRec(node.children);
    }
  };
  sortRec(roots);
  return roots;
}

function flatten(
  nodes: TreeNode[],
  collapsed: Set<string>,
  depth: number,
  out: Row[],
  visited: Set<string>
) {
  for (const node of nodes) {
    const id = node.span.span_id;
    if (visited.has(id)) continue;
    visited.add(id);
    out.push({ node, depth });
    if (node.children.length > 0 && !collapsed.has(id)) {
      flatten(node.children, collapsed, depth + 1, out, visited);
    }
  }
}

const TICKS = [0, 0.25, 0.5, 0.75, 1];

export function TraceWaterfall({
  spans,
  traceStartedAt,
  traceDurationMs,
  traceEndedAt,
  onSelect,
  selectedId,
  onVisibleSpansChange,
}: {
  spans: SpanDetail[];
  traceStartedAt: string;
  traceDurationMs?: number | null;
  traceEndedAt?: string | null;
  onSelect: (span: SpanDetail) => void;
  selectedId?: string | null;
  onVisibleSpansChange?: (spans: SpanDetail[]) => void;
}) {
  const [collapsed, setCollapsed] = useState<Set<string>>(() => new Set());
  const [activeType, setActiveType] = useState<string | null>(null);
  const timeline = useRef<HTMLDivElement>(null);
  const { t } = useI18n();

  const parsedTraceStart = Date.parse(traceStartedAt);
  const spanStarts = spans
    .map(startMs)
    .filter((v): v is number => v !== null);
  const origin =
    spanStarts.length === 0
      ? Number.isNaN(parsedTraceStart)
        ? 0
        : parsedTraceStart
      : Number.isNaN(parsedTraceStart)
        ? Math.min(...spanStarts)
        : Math.min(parsedTraceStart, ...spanStarts);

  const forest = useMemo(() => buildForest(spans, origin), [spans, origin]);

  const rows = useMemo(() => {
    const out: Row[] = [];
    flatten(forest, collapsed, 0, out, new Set());
    return out;
  }, [forest, collapsed]);

  useEffect(() => {
    onVisibleSpansChange?.(rows.map(({ node }) => node.span));
  }, [rows, onVisibleSpansChange]);

  // 时间轴始终按全部 span 计算，折叠不改变刻度
  const end = useMemo(
    () =>
      spans.reduce(
        (max, span) =>
          Math.max(max, (startMs(span) ?? origin) + durationMs(span)),
        origin + 1
      ),
    [spans, origin]
  );
  const parsedEnd = traceEndedAt ? Date.parse(traceEndedAt) : NaN;
  const traceDuration = traceDurationMs != null && Number.isFinite(traceDurationMs)
    ? Math.max(traceDurationMs, 0)
    : Number.isFinite(parsedEnd) && Number.isFinite(parsedTraceStart)
      ? Math.max(parsedEnd - parsedTraceStart, 0) : null;
  const total = Math.max(end - origin, (Number.isFinite(parsedTraceStart) ? parsedTraceStart - origin : 0) + (traceDuration ?? 0), 1);

  // 图例按全部 span 统计，折叠子树时不会忽然少一种类型
  const presentTypes = Array.from(new Set(spans.map((s) => s.span_type)));
  const showLegend = presentTypes.length > 0;
  const collapsibleIds = useMemo(() => {
    const ids = new Set<string>();
    const visited = new Set<string>();
    const walk = (list: TreeNode[]) => {
      for (const node of list) {
        if (visited.has(node.span.span_id)) continue;
        visited.add(node.span.span_id);
        if (node.children.length > 0) {
          ids.add(node.span.span_id);
          walk(node.children);
        }
      }
    };
    walk(forest);
    return ids;
  }, [forest]);
  const hasChildSpans = collapsibleIds.size > 0;
  const allCollapsed =
    hasChildSpans && Array.from(collapsibleIds).every((id) => collapsed.has(id));

  const toggle = (spanId: string) => {
    setCollapsed((prev) => {
      const next = new Set(prev);
      if (next.has(spanId)) next.delete(spanId);
      else next.add(spanId);
      return next;
    });
  };

  return (
    <div className="ws">
      {(showLegend || hasChildSpans) && (
        <div className="ws-toolbar">
          {showLegend ? (
            <div className="ws-legend" aria-label={t("Span 类型图例")}>
              {presentTypes.map((type) => {
                const meta = metaOf(type);
                return (
                  <button
                    type="button"
                    className="ws-legend__item"
                    key={type}
                    aria-pressed={activeType === type}
                    aria-label={t("高亮 {type} Span", { type: meta.label })}
                    onClick={() => setActiveType((current) => current === type ? null : type)}
                  >
                    <span
                      className="ws-legend__dot"
                      style={{ background: meta.color }}
                      aria-hidden
                    />
                    {meta.label}
                    {activeType === type && <span aria-hidden>✓</span>}
                  </button>
                );
              })}
            </div>
          ) : (
            <span />
          )}
          {hasChildSpans && (
            <div className="ws-actions">
              <Button
                type="text"
                size="small"
                icon={<ShrinkOutlined />}
                onClick={() => setCollapsed(new Set(collapsibleIds))}
                disabled={allCollapsed}
              >
                {t("全部折叠")}
              </Button>
              <Button
                type="text"
                size="small"
                icon={<ExpandAltOutlined />}
                onClick={() => setCollapsed(new Set())}
                disabled={collapsed.size === 0}
              >
                {t("全部展开")}
              </Button>
            </div>
          )}
        </div>
      )}

      <div className="ws-scroll">
        <div
          className="ws-inner"
          ref={timeline}
          onMouseMove={(event) => {
            const track = (event.target as HTMLElement).closest<HTMLElement>(".ws-track");
            const element = timeline.current;
            if (!element) return;
            element.classList.toggle("ws-inner--cursor", Boolean(track));
            if (track) {
              const rect = track.getBoundingClientRect();
              const ratio = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
              element.style.setProperty("--ws-cursor", `${ratio * 100}%`);
            }
          }}
          onMouseLeave={() => timeline.current?.classList.remove("ws-inner--cursor")}
        >
          <div className="ws-row ws-row--head">
            <div className="ws-name ws-head">Span</div>
            <div className="ws-track ws-axis">
              {TICKS.map((pct, i) => (
                <span
                  key={pct}
                  className={`ws-tick ${i === 0 ? "ws-tick--first" : ""} ${
                    i === TICKS.length - 1 ? "ws-tick--last" : ""
                  }`}
                  style={{ left: `${pct * 100}%` }}
                >
                  {formatOffset(total * pct)}
                </span>
              ))}
            </div>
            <div className="ws-dur ws-head">{t("耗时 / 占比")}</div>
          </div>

          {rows.map((row) => {
            const { node, depth } = row;
            const span = node.span;
            const meta = metaOf(span.span_type);
            const offset = node.start - origin;
            const left = Math.min((offset / total) * 100, 100);
            const width = Math.max(
              Math.min((node.duration / total) * 100, 100 - left),
              0.4
            );
            const failed = span.status === "error" || span.status === "failed";
            const hasChildren = node.children.length > 0;
            const isCollapsed = collapsed.has(span.span_id);
            const selected = selectedId === span.span_id;
            const label = [
              span.name,
              meta.label,
              formatDuration(node.duration),
              `+${formatOffset(offset)}`,
              ...(failed ? [t("失败")] : []),
              ...(hasChildren
                ? [t("{count} 个子 Span", { count: node.children.length })]
                : []),
            ].join(" · ");

            return (
              <div
                key={span.span_id}
                className={`ws-row${failed ? " ws-row--failed" : ""}${
                  selected ? " ws-row--selected" : ""
                }${activeType && activeType !== span.span_type ? " ws-row--dimmed" : ""}${activeType === span.span_type ? " ws-row--matched" : ""}`}
                role="button"
                tabIndex={0}
                aria-label={label}
                aria-expanded={hasChildren ? !isCollapsed : undefined}
                onClick={() => onSelect(span)}
                onKeyDown={(e) => {
                  if (e.target !== e.currentTarget) return;
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    onSelect(span);
                  } else if (hasChildren && e.key === "ArrowRight" && isCollapsed) {
                    e.preventDefault();
                    toggle(span.span_id);
                  } else if (hasChildren && e.key === "ArrowLeft" && !isCollapsed) {
                    e.preventDefault();
                    toggle(span.span_id);
                  }
                }}
              >
                <div className="ws-name" style={{ paddingLeft: 8 + depth * 18 }}>
                  {Array.from({ length: depth }).map((_, i) => (
                    <span
                      key={i}
                      className="ws-guide"
                      style={{ left: 8 + i * 18 + 6 }}
                      aria-hidden
                    />
                  ))}
                  {hasChildren ? (
                    <button
                      type="button"
                      className="ws-toggle"
                      aria-label={isCollapsed ? t("展开子 Span") : t("折叠子 Span")}
                      aria-expanded={!isCollapsed}
                      title={isCollapsed ? t("展开子 Span") : t("折叠子 Span")}
                      onClick={(e) => {
                        e.stopPropagation();
                        toggle(span.span_id);
                      }}
                    >
                      {isCollapsed ? <RightOutlined /> : <DownOutlined />}
                    </button>
                  ) : (
                    <span className="ws-toggle ws-toggle--empty" aria-hidden />
                  )}
                  <span
                    className="ws-type-dot"
                    style={{ background: meta.color }}
                    aria-hidden
                  />
                  <span className="ws-name__text" title={span.name}>
                    {span.name}
                  </span>
                  <span className="ws-name__type">{meta.label}</span>
                  {hasChildren && (
                    <span className="ws-name__count tnum">{node.children.length}</span>
                  )}
                  {failed && <span className="ws-flag">{t("失败")}</span>}
                </div>

                <div className="ws-track">
                  {[0.25, 0.5, 0.75].map((pct) => (
                    <span
                      key={pct}
                      className="ws-gridline"
                      style={{ left: `${pct * 100}%` }}
                      aria-hidden
                    />
                  ))}
                  <Tooltip
                    title={
                      <div>
                        <div>{span.name}</div>
                        <div>
                          {meta.label} · {formatDuration(node.duration)}
                        </div>
                        <div>{t("开始于 +{offset}", { offset: formatOffset(offset) })}</div>
                      </div>
                    }
                  >
                    <span
                      className={`ws-bar${failed ? " ws-bar--failed" : ""}`}
                      style={{
                        left: `${left}%`,
                        width: `${width}%`,
                        background: meta.color,
                      }}
                      aria-hidden
                    />
                  </Tooltip>
                </div>

                <div className="ws-dur">
                  <span>{formatDuration(node.duration)}</span>
                  <span className="ws-dur__share" title={t("占 Trace 总耗时；并行 Span 占比不相加")}>
                    {traceDuration != null && traceDuration > 0 ? `${(node.duration / traceDuration * 100).toFixed(1)}%` : "—"}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
