import { Progress, Tooltip } from "antd";
import type { DimensionScore } from "../../../types/evaluation";
import { DIMENSION_KEYS, dimensionLabel } from "../../../types/evaluation";
import { useI18n } from "../../../i18n";
import { formatScore, scoreColor } from "../charts";

export function DimensionProgress({
  dimensions,
  weights,
}: {
  dimensions: Record<string, DimensionScore>;
  weights?: Record<string, number>;
}) {
  const { t } = useI18n();
  return (
    <div className="dimension-list">
      {DIMENSION_KEYS.filter((key) => dimensions[key] !== undefined).map((key) => {
        const dimension = dimensions[key];
        const score = dimension?.score ?? null;
        const weight = weights?.[key] ?? dimension?.weight;
        return (
          <div className="dimension-row" key={key}>
            <div className="dimension-row__head">
              <span className="dimension-row__name">{dimensionLabel(key)}</span>
              <span className="dimension-row__meta">
                {weight != null ? t("权重 {weight}%", { weight }) : null}
                <strong style={{ color: scoreColor(score), marginLeft: 8 }}>
                  {formatScore(score)}
                </strong>
              </span>
            </div>
            <Tooltip
              title={
                score == null
                  ? dimension?.reason || t("该维度没有可用证据")
                  : dimension?.passed === false
                    ? t("低于及格阈值")
                    : t("该维度得分")
              }
            >
              <div>
                <Progress
                  percent={score ?? 0}
                  showInfo={false}
                  size="small"
                  strokeColor={scoreColor(score)}
                  trailColor="var(--at-track)"
                />
              </div>
            </Tooltip>
            {score == null && dimension?.reason && (
              <div className="dimension-row__reason">{dimension.reason}</div>
            )}
          </div>
        );
      })}
    </div>
  );
}
