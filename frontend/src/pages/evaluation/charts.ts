// Evaluation Center 图表与分数色板：统一从 utils/echarts 的双主题色板派生，
// 保证与 Overview、Trace 链路使用同一套语义色。

import { useMemo } from "react";
import { useTheme } from "../../context/ThemeContext";
import { getChartPalette as getBasePalette } from "../../utils/echarts";

export const FONT =
  '"Inter", system-ui, -apple-system, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif';

export interface ChartPalette {
  isDark: boolean;
  text: string;
  muted: string;
  grid: string;
  axis: string;
  brand: string;
  brandSoft: string;
  good: string;
  critical: string;
  surface: string;
  elevated: string;
  series: string[];
}

function build(isDark: boolean): ChartPalette {
  const base = getBasePalette(isDark ? "dark" : "light");
  return {
    isDark,
    text: base.text,
    muted: base.muted,
    grid: base.grid,
    axis: base.axis,
    brand: base.brand,
    brandSoft: base.brandSoft,
    good: base.good,
    critical: base.critical,
    surface: base.surface,
    elevated: base.elevated,
    series: base.categorical,
  };
}

const LIGHT_PALETTE = build(false);
const DARK_PALETTE = build(true);

// 兼容仍引用旧色板常量的代码；新代码请使用 useChartPalette()。
export const CHART_TEXT = LIGHT_PALETTE.text;
export const CHART_MUTED = LIGHT_PALETTE.muted;
export const CHART_GRID = LIGHT_PALETTE.grid;
export const CHART_AXIS = LIGHT_PALETTE.axis;
export const BRAND = LIGHT_PALETTE.brand;
export const GOOD = LIGHT_PALETTE.good;
export const CRITICAL = LIGHT_PALETTE.critical;
export const SERIES_COLORS = LIGHT_PALETTE.series;

/** 随主题切换的图表色板；对象在主题变化时保持稳定，适合作为 useMemo 依赖 */
export function useChartPalette(): ChartPalette {
  const { isDark } = useTheme();
  return useMemo(() => (isDark ? DARK_PALETTE : LIGHT_PALETTE), [isDark]);
}

/** 分数色直接用设计令牌，HTML 文本自动跟随亮/暗主题 */
export function scoreColor(score: number | null | undefined): string {
  if (score == null) return "var(--at-muted)";
  if (score >= 80) return "var(--at-good)";
  if (score >= 60) return "var(--at-brand)";
  return "var(--at-critical)";
}

export function formatScore(score: number | null | undefined): string {
  return score == null ? "N/A" : score.toFixed(1);
}

export function formatPercent(rate: number | null | undefined): string {
  return rate == null ? "N/A" : `${(rate * 100).toFixed(1)}%`;
}
