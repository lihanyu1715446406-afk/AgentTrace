import { Tooltip } from "antd";
import { useI18n } from "../i18n";

type StatusTone = "good" | "critical" | "brand" | "warning" | "muted";

const STATUS_META: Record<string, { tone: StatusTone; label: string }> = {
  success: { tone: "good", label: "成功" },
  failed: { tone: "critical", label: "失败" },
  error: { tone: "critical", label: "失败" },
  running: { tone: "brand", label: "运行中" },
  pending: { tone: "warning", label: "等待中" },
  queued: { tone: "brand", label: "排队中" },
  paused: { tone: "warning", label: "已暂停" },
  completed: { tone: "good", label: "已完成" },
  cancelled: { tone: "muted", label: "已取消" },
  timeout: { tone: "critical", label: "超时" },
  skipped: { tone: "muted", label: "已跳过" },
};

/** 统一状态徽章：实心圆点 + 半透明语义底色；状态色与 span 系列色互不借用 */
export function StatusBadge({ status }: { status: string }) {
  const { t } = useI18n();
  const meta = STATUS_META[status] ?? { tone: "muted" as StatusTone, label: status };
  return (
    <Tooltip title={`status: ${status}`}>
      <span className={`status-badge status-badge--${meta.tone}`}>
        <span className="status-badge__dot" aria-hidden />
        {STATUS_META[status] ? t(meta.label) : meta.label}
      </span>
    </Tooltip>
  );
}

/** 兼容旧命名，页面可继续 import { StatusTag } */
export const StatusTag = StatusBadge;
