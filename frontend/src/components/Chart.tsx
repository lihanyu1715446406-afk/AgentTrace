import ReactEChartsCore from "echarts-for-react/lib/core";
import type { EChartsReactProps } from "echarts-for-react/lib/types";
import { echarts } from "../utils/echarts";

export type ChartProps = Omit<EChartsReactProps, "echarts">;

/** 统一图表入口：始终使用按需注册的 echarts 实例，避免全量打包 */
export function Chart(props: ChartProps) {
  return <ReactEChartsCore echarts={echarts} {...props} />;
}
