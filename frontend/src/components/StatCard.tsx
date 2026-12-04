import type { ReactNode } from "react";
import { Card, Skeleton } from "antd";

export type StatTone = "default" | "brand" | "good" | "warning" | "critical";

export interface StatCardProps {
  title: ReactNode;
  value: ReactNode;
  prefix?: ReactNode;
  /** 数值后的单位或说明，如「条」「%」 */
  suffix?: ReactNode;
  /** 数值下方的辅助说明（失败数 / 总量等） */
  hint?: ReactNode;
  icon?: ReactNode;
  tone?: StatTone;
  loading?: boolean;
}

/** 统一 KPI 指标卡：标题 + 大号等宽数值 + 辅助说明，告警态用语义色高亮 */
export function StatCard({
  title,
  value,
  prefix,
  suffix,
  hint,
  icon,
  tone = "default",
  loading = false,
}: StatCardProps) {
  return (
    <Card className={`stat-card stat-card--${tone}`}>
      <div className="stat-card__head">
        <span className="stat-card__title">{title}</span>
        {icon && (
          <span className="stat-card__icon" aria-hidden>
            {icon}
          </span>
        )}
      </div>
      {loading ? (
        <Skeleton.Input active size="small" className="stat-card__skeleton" />
      ) : (
        <div className="stat-card__value tnum">
          {prefix != null && <span className="stat-card__prefix">{prefix}</span>}
          {value}
          {suffix != null && <span className="stat-card__suffix">{suffix}</span>}
        </div>
      )}
      {hint && <div className="stat-card__hint tnum">{hint}</div>}
    </Card>
  );
}
