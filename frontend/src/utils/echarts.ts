// ECharts 按需引入：只注册项目实际用到的柱 / 线 / 雷达三类图表与必要组件，
// 避免全量 echarts 进入产物（原先约 1 MB 的 echarts chunk）。
import { useMemo } from "react";
import * as echarts from "echarts/core";
import { BarChart, LineChart, RadarChart } from "echarts/charts";
import {
  GridComponent,
  LegendComponent,
  RadarComponent,
  TooltipComponent,
} from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import { useTheme, type ThemeMode } from "../context/ThemeContext";

echarts.use([
  BarChart,
  LineChart,
  RadarChart,
  GridComponent,
  LegendComponent,
  RadarComponent,
  TooltipComponent,
  CanvasRenderer,
]);

export { echarts };

export function areaGradient(color: string) {
  return new echarts.graphic.LinearGradient(0, 0, 0, 1, [
    { offset: 0, color: `${color}33` },
    { offset: 1, color: `${color}00` },
  ]);
}

export interface ChartPalette {
  /** 正文 / 图例文字 */
  text: string;
  /** 轴标签、次级说明 */
  muted: string;
  /** 分割线 */
  grid: string;
  /** 坐标轴线 */
  axis: string;
  /** 图表所在卡片表面 */
  surface: string;
  /** 悬浮层 / Tooltip 背景 */
  elevated: string;
  border: string;
  brand: string;
  /** 品牌色半透明填充（面积图等） */
  brandSoft: string;
  /** 分类系列色（模型名等），与状态色、span 类型色互不借用 */
  categorical: string[];
  good: string;
  warning: string;
  critical: string;
  /** Chain / Agent / Memory 等其余 span 类型 */
  other: string;
  seriesLlm: string;
  seriesTool: string;
  seriesRetrieval: string;
  seriesOther: string;
  font: string;
}

/** 与 tokens.css 保持一致的双主题图表配色 */
export function getChartPalette(mode: ThemeMode): ChartPalette {
  const font = getComputedStyleFont();
  if (mode === "light") {
    return {
      text: "#0b0f17",
      muted: "#6b7280",
      grid: "#eef0f3",
      axis: "#e5e7eb",
      surface: "#ffffff",
      elevated: "#ffffff",
      border: "#e5e7eb",
      brand: "#2a78d6",
      brandSoft: "rgba(42, 120, 214, 0.10)",
      categorical: ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#898781"],
      good: "#0ca30c",
      warning: "#d97706",
      critical: "#d03b3b",
      other: "#898781",
      seriesLlm: "#2a78d6",
      seriesTool: "#eb6834",
      seriesRetrieval: "#1baf7a",
      seriesOther: "#898781",
      font,
    };
  }
  return {
    text: "#eef1f6",
    muted: "#8b93a1",
    grid: "rgba(255, 255, 255, 0.05)",
    axis: "rgba(255, 255, 255, 0.12)",
    surface: "#11151d",
    elevated: "#171c26",
    border: "rgba(255, 255, 255, 0.1)",
    brand: "#3b82f6",
    brandSoft: "rgba(59, 130, 246, 0.16)",
    categorical: ["#3b82f6", "#f97316", "#10b981", "#eab308", "#ec4899", "#64748b"],
    good: "#22c55e",
    warning: "#f59e0b",
    critical: "#ef4444",
    other: "#64748b",
    seriesLlm: "#3b82f6",
    seriesTool: "#f97316",
    seriesRetrieval: "#10b981",
    seriesOther: "#64748b",
    font,
  };
}

function getComputedStyleFont(): string {
  if (typeof window === "undefined") {
    return 'system-ui, -apple-system, "Segoe UI", "PingFang SC", sans-serif';
  }
  return (
    getComputedStyle(document.documentElement).getPropertyValue("--at-font").trim() ||
    'system-ui, -apple-system, "Segoe UI", "PingFang SC", sans-serif'
  );
}

/** 跟随当前主题的图表配色；所有图表在主题切换时自动重绘 */
export function useChartPalette(): ChartPalette {
  const { mode } = useTheme();
  return useMemo(() => getChartPalette(mode), [mode]);
}
