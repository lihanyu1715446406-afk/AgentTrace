import { Tooltip } from "antd";
import { formatDateTime, formatRelativeTime } from "../utils/format";

/** 表格里显示相对时间，悬停给出精确时间，避免一列全是长日期 */
export function TimeText({ value }: { value: string | null | undefined }) {
  if (!value) return <span>-</span>;
  return (
    <Tooltip title={formatDateTime(value)}>
      <span className="tnum">{formatRelativeTime(value)}</span>
    </Tooltip>
  );
}
