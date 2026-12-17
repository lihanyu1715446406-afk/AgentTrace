import { useEffect, useId, useMemo, useRef, useState, type ReactNode } from "react";
import { Button } from "antd";
import {
  CheckOutlined,
  CopyOutlined,
  DownOutlined,
  UpOutlined,
} from "@ant-design/icons";
import { useI18n } from "../i18n";

export interface JsonViewerProps {
  label: string;
  value: unknown;
  /** 超过该行数时默认折叠 */
  collapseAfter?: number;
  emptyText?: string;
}

interface Rendered {
  text: string;
  isJson: boolean;
}

/** 字符串若是格式化 JSON（以 { 或 [ 开头且可解析）则高亮，否则按纯文本降级 */
function renderValue(value: unknown): Rendered {
  if (value === null || value === undefined) return { text: "", isJson: false };
  if (typeof value === "string") {
    const trimmed = value.trim();
    const looksJson =
      (trimmed.startsWith("{") && trimmed.endsWith("}")) ||
      (trimmed.startsWith("[") && trimmed.endsWith("]"));
    if (looksJson) {
      try {
        return { text: JSON.stringify(JSON.parse(trimmed), null, 2), isJson: true };
      } catch {
        return { text: value, isJson: false };
      }
    }
    return { text: value, isJson: false };
  }
  try {
    return { text: JSON.stringify(value, null, 2) ?? String(value), isJson: true };
  } catch {
    return { text: String(value), isJson: false };
  }
}

const TOKEN_RE =
  /("(?:\\.|[^"\\])*")(\s*:)?|\b(true|false|null)\b|(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)/g;

/** 轻量 JSON 语法高亮：零依赖 Token 化，只对 key / string / number / boolean / null 着色 */
function highlightJson(text: string): ReactNode[] {
  const nodes: ReactNode[] = [];
  let last = 0;
  let match: RegExpExecArray | null;
  let key = 0;
  TOKEN_RE.lastIndex = 0;
  while ((match = TOKEN_RE.exec(text)) !== null) {
    if (match.index > last) nodes.push(text.slice(last, match.index));
    if (match[1] !== undefined) {
      nodes.push(
        <span key={key++} className={match[2] ? "json-token json-token--key" : "json-token json-token--string"}>
          {match[1]}
        </span>
      );
      if (match[2]) nodes.push(match[2]);
    } else if (match[3] !== undefined) {
      nodes.push(
        <span
          key={key++}
          className={`json-token ${match[3] === "null" ? "json-token--null" : "json-token--bool"}`}
        >
          {match[3]}
        </span>
      );
    } else {
      nodes.push(
        <span key={key++} className="json-token json-token--number">
          {match[4]}
        </span>
      );
    }
    last = TOKEN_RE.lastIndex;
  }
  if (last < text.length) nodes.push(text.slice(last));
  return nodes;
}

/** 可复制、可折叠、带语法高亮的 JSON / 文本查看器 */
export function JsonViewer({
  label,
  value,
  collapseAfter = 24,
  emptyText,
}: JsonViewerProps) {
  const { t } = useI18n();
  const { text, isJson } = useMemo(() => renderValue(value), [value]);
  const [copied, setCopied] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const timer = useRef<number | undefined>(undefined);
  const contentId = useId();

  useEffect(() => {
    setExpanded(false);
    setCopied(false);
    window.clearTimeout(timer.current);
  }, [text]);

  useEffect(() => () => window.clearTimeout(timer.current), []);

  const lineCount = text ? text.split("\n").length : 0;
  const collapsible = isJson && (lineCount > collapseAfter || text.length > 4000);
  const collapsed = collapsible && !expanded;

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      window.clearTimeout(timer.current);
      timer.current = window.setTimeout(() => setCopied(false), 1500);
    } catch {
      // 非安全上下文或浏览器拒绝授权时静默失败，内容仍可手动选中
    }
  };

  return (
    <div className="json-block">
      <div className="json-block__head">
        <span>{label}</span>
        <span className="json-block__actions">
          {collapsible && (
            <Button
              type="text"
              size="small"
              icon={collapsed ? <DownOutlined /> : <UpOutlined />}
              onClick={() => setExpanded((v) => !v)}
              aria-expanded={!collapsed}
              aria-controls={contentId}
            >
              {collapsed ? t("展开全部（{lines} 行）", { lines: lineCount }) : t("收起")}
            </Button>
          )}
          {text && (
            <Button
              type="text"
              size="small"
              icon={copied ? <CheckOutlined /> : <CopyOutlined />}
              onClick={copy}
            >
              {copied ? t("已复制") : t("复制")}
            </Button>
          )}
        </span>
      </div>
      {text ? (
        <div className="json-block__body">
          <pre
            id={contentId}
            tabIndex={0}
            aria-label={label}
            className={`json-block__pre${isJson ? " json-viewer" : ""}${
              collapsed ? " json-block__pre--collapsed" : ""
            }`}
          >
            {isJson ? highlightJson(text) : text}
          </pre>
          {collapsed && <div className="json-block__fade" aria-hidden />}
        </div>
      ) : (
        <div className="json-block__empty">{emptyText ?? t("无")}</div>
      )}
    </div>
  );
}

/** 兼容旧命名，页面可继续 import { JsonBlock } */
export const JsonBlock = JsonViewer;
