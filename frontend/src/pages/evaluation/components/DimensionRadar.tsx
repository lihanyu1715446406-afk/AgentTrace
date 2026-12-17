import { Chart } from "../../../components/Chart";
import type { DimensionScore } from "../../../types/evaluation";
import { DIMENSION_KEYS, dimensionLabel } from "../../../types/evaluation";
import { useI18n } from "../../../i18n";
import { FONT, useChartPalette } from "../charts";

export function DimensionRadar({
  dimensions,
  height = 300,
}: {
  dimensions: Record<string, DimensionScore>;
  height?: number;
}) {
  const palette = useChartPalette();
  const { t } = useI18n();

  // 不把 N/A 画成 0：只对有证据的维度绘制雷达，N/A 维度在下方明确列出。
  const applicableKeys = DIMENSION_KEYS.filter(
    (key) => dimensions[key]?.score != null
  );
  const plottedKeys = applicableKeys.length ? applicableKeys : DIMENSION_KEYS;
  const indicators = plottedKeys.map((key) => ({
    name: dimensionLabel(key),
    max: 100,
  }));
  const values = plottedKeys.map((key) => dimensions[key]?.score ?? 0);
  const notApplicable = DIMENSION_KEYS.filter(
    (key) => !plottedKeys.includes(key)
  ).map((key) => dimensionLabel(key));
  const tooltipLines = DIMENSION_KEYS.map((key) => {
    const dimension = dimensions[key];
    return `${dimensionLabel(key)}: ${
      dimension?.score == null ? "N/A" : dimension.score.toFixed(1)
    }`;
  });
  const option = {
    animationDuration: 500,
    textStyle: { fontFamily: FONT, color: palette.text },
    tooltip: {
      trigger: "item",
      formatter: () => tooltipLines.join("<br/>"),
      backgroundColor: palette.elevated,
      borderColor: palette.axis,
      textStyle: { color: palette.text, fontSize: 12 },
    },
    radar: {
      indicator: indicators,
      radius: "64%",
      splitNumber: 4,
      axisName: { color: palette.text, fontSize: 11 },
      axisLine: { lineStyle: { color: palette.axis } },
      splitLine: { lineStyle: { color: palette.grid } },
      splitArea: {
        areaStyle: { color: [palette.surface, palette.elevated] },
      },
    },
    series: [
      {
        type: "radar",
        data: [
          {
            value: values,
            name: t("能力得分"),
            lineStyle: { color: palette.brand, width: 2 },
            itemStyle: { color: palette.brand },
            areaStyle: { color: palette.brandSoft },
            symbolSize: 8,
          },
        ],
      },
    ],
  };
  return (
    <div>
      <Chart option={option} style={{ height }} notMerge />
      <div className="chart-note">
        {notApplicable.length
          ? t("N/A 维度未纳入雷达：{list}；不参与综合评分，完整七维见右侧列表。", {
              list: notApplicable.join(", "),
            })
          : t("七维能力均已有证据。")}
      </div>
    </div>
  );
}

export function hasAnyScore(dimensions: Record<string, DimensionScore>): boolean {
  return DIMENSION_KEYS.some((key) => dimensions[key]?.score != null);
}
