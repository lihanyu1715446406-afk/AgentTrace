import { useMemo, useState } from "react";
import { Button, Tooltip } from "antd";
import {
  DownOutlined,
  ExpandAltOutlined,
  RightOutlined,
  ShrinkOutlined,
} from "@ant-design/icons";
import type { SpanDetail } from "../types";
import { formatDuration, formatOffset } from "../utils/format";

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

  const sortRec = (list: TreeNode[]) => {
    list.sort(
      (a, b) =>
        a.start - b.start || b.duration - a.duration
    );
    for (const node of list) sortRec(node.children);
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
  onSelect,
  selectedId,
}: {
  spans: SpanDetail[];
  traceStartedAt: string;
  onSelect: (span: SpanDetail) => void;
  selectedId?: string | null;
}) {
  const [collapsed, setCollapsed] = useState<Set<string>>(() => new Set());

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
  const total = Math.max(end - origin, 1);

  // 图例按全部 span 统计，折叠子树时不会忽然少一种类型
  const presentTypes = Array.from(new Set(spans.map((s) => s.span_type)));
  const showLegend = presentTypes.length > 1;
  const collapsibleIds = useMemo(() => {
    const ids = new Set<string>();
    const walk = (list: TreeNode[]) => {
      for (const node of list) {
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
            <div className="ws-legend" aria-label="Span 类型图例">
              {presentTypes.map((type) => {
                const meta = metaOf(type);
                return (
                  <span className="ws-legend__item" key={type}>
                    <span
                      className="ws-legend__dot"
                      style={{ background: meta.color }}
                      aria-hidden
                    />
                    {meta.label}
                  </span>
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
                全部折叠
              </Button>
              <Button
                type="text"
                size="small"
                icon={<ExpandAltOutlined />}
                onClick={() => setCollapsed(new Set())}
                disabled={collapsed.size === 0}
              >
                全部展开
              </Button>
            </div>
          )}
        </div>
      )}

      <div className="ws-scroll">
        <div className="ws-inner">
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
            <div className="ws-dur ws-head">耗时</div>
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
            const label = `${span.name}，${meta.label}，耗时 ${formatDuration(
              node.duration
            )}，开始于 +${formatOffset(offset)}${failed ? "，失败" : ""}${
              hasChildren ? `，含 ${node.children.length} 个子 Span` : ""
            }`;

            return (
              <div
                key={span.span_id}
                className={`ws-row${failed ? " ws-row--failed" : ""}${
                  selected ? " ws-row--selected" : ""
                }`}
                role="button"
                tabIndex={0}
                aria-label={label}
                aria-expanded={hasChildren ? !isCollapsed : undefined}
                onClick={() => onSelect(span)}
                onKeyDown={(e) => {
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
                    <span
                      className="ws-toggle"
                      role="presentation"
                      title={isCollapsed ? "展开子 Span" : "折叠子 Span"}
                      onClick={(e) => {
                        e.stopPropagation();
                        toggle(span.span_id);
                      }}
                    >
                      {isCollapsed ? <RightOutlined /> : <DownOutlined />}
                    </span>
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
                  {failed && <span className="ws-flag">失败</span>}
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
                        <div>开始于 +{formatOffset(offset)}</div>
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

                <div className="ws-dur">{formatDuration(node.duration)}</div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
