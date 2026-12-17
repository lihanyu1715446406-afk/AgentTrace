import { Fragment, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { useI18n } from "../i18n";

/** 只生成 React 文本节点和站内链接，不执行报告中的 HTML 或外部 URL。 */
export function TraceLinks({ text }: { text: string }) {
  return <>{text.split(/(\btr-[A-Za-z0-9]+(?:[-_][A-Za-z0-9]+)*)/g).map((part, index) =>
    /^tr-[A-Za-z0-9]+(?:[-_][A-Za-z0-9]+)*$/.test(part)
      ? <Link key={index} className="mono" to={`/traces/${encodeURIComponent(part)}`}>{part}</Link>
      : <Fragment key={index}>{part}</Fragment>
  )}</>;
}

function inline(text: string): ReactNode {
  return text.split(/(\*\*[^*\n]+\*\*|`[^`\n]+`)/g).map((part, index) =>
    part.startsWith("**") && part.endsWith("**")
      ? <strong key={index}><TraceLinks text={part.slice(2, -2)} /></strong>
      : part.startsWith("`") && part.endsWith("`")
        ? <code key={index}><TraceLinks text={part.slice(1, -1)} /></code>
        : <TraceLinks key={index} text={part} />
  );
}

export function ReportContent({ text }: { text: string }) {
  const { t } = useI18n();
  const lines = text.replace(/\r\n?/g, "\n").split("\n");
  const blocks: ReactNode[] = [];
  let index = 0;
  while (index < lines.length) {
    const key = index;
    const line = lines[index];
    if (!line.trim()) { index++; continue; }
    if (/^\s*(?:-{3,}|\*{3,}|_{3,})\s*$/.test(line)) {
      blocks.push(<hr key={key} />); index++; continue;
    }
    if (/^\s*```/.test(line)) {
      const code: string[] = [];
      index++;
      while (index < lines.length && !/^\s*```/.test(lines[index])) code.push(lines[index++]);
      if (index < lines.length) index++;
      blocks.push(<pre key={key}><code>{code.join("\n")}</code></pre>);
      continue;
    }
    const heading = line.match(/^\s*#{1,6}\s+(.+)$/);
    if (heading) { blocks.push(<h3 key={key}>{inline(heading[1])}</h3>); index++; continue; }
    const list = line.match(/^\s*(?:([-*+])|(\d+)[.)])\s+(.+)$/);
    if (list) {
      const ordered = Boolean(list[2]);
      const items: ReactNode[] = [];
      const pattern = ordered ? /^\s*\d+[.)]\s+(.+)$/ : /^\s*[-*+]\s+(.+)$/;
      while (index < lines.length) {
        const item = lines[index].match(pattern);
        if (!item) break;
        items.push(<li key={index++}>{inline(item[1])}</li>);
      }
      blocks.push(ordered ? <ol start={Number(list[2])} key={key}>{items}</ol> : <ul key={key}>{items}</ul>);
      continue;
    }
    const paragraph = [line];
    index++;
    while (index < lines.length && lines[index].trim() && !/^\s*(?:#{1,6}\s|```|[-*+]\s|\d+[.)]\s)/.test(lines[index])) {
      paragraph.push(lines[index++]);
    }
    blocks.push(<p key={key}>{inline(paragraph.join("\n"))}</p>);
  }
  return <div className="report-content">{blocks.length ? blocks : <p className="muted-inline">{t("暂无报告正文")}</p>}</div>;
}
