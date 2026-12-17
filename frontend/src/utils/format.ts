// 全局展示格式化：数字、耗时、成本、时间。
// 规则集中在这里，避免各页面各写一套（0.00030000 / 20000 / toLocaleString 混杂）。

import { getIntlLocale, translate } from "../i18n";

const numberFormatters = new Map<string, Intl.NumberFormat>();
const compactFormatters = new Map<string, Intl.NumberFormat>();
const relativeFormatters = new Map<string, Intl.RelativeTimeFormat>();

function numberFormatter(): Intl.NumberFormat {
  const locale = getIntlLocale();
  let formatter = numberFormatters.get(locale);
  if (!formatter) {
    formatter = new Intl.NumberFormat(locale);
    numberFormatters.set(locale, formatter);
  }
  return formatter;
}

function compactFormatter(): Intl.NumberFormat {
  const locale = getIntlLocale();
  let formatter = compactFormatters.get(locale);
  if (!formatter) {
    formatter = new Intl.NumberFormat(locale, {
      notation: "compact",
      maximumFractionDigits: 1,
    });
    compactFormatters.set(locale, formatter);
  }
  return formatter;
}

function relativeFormatter(): Intl.RelativeTimeFormat {
  const locale = getIntlLocale();
  let formatter = relativeFormatters.get(locale);
  if (!formatter) {
    formatter = new Intl.RelativeTimeFormat(locale, { numeric: "auto" });
    relativeFormatters.set(locale, formatter);
  }
  return formatter;
}

function isNum(v: unknown): v is number {
  return typeof v === "number" && Number.isFinite(v);
}

/** 后端 Decimal 常被 JSON 序列化成字符串（如 "0.00010000"），统一转成数字 */
function toNum(v: unknown): number | null {
  if (isNum(v)) return v;
  if (typeof v === "string" && v.trim() !== "") {
    const n = Number(v);
    return Number.isFinite(n) ? n : null;
  }
  return null;
}

export function formatNumber(value: number | null | undefined): string {
  if (!isNum(value)) return "-";
  return numberFormatter().format(value);
}

export function formatCompactNumber(value: number | null | undefined): string {
  if (!isNum(value)) return "-";
  if (Math.abs(value) < 1000) return numberFormatter().format(value);
  return compactFormatter().format(value);
}

/** 毫秒 → 人类可读耗时：850 ms / 20.0 s / 1 min 20 s / 1 h 5 min */
export function formatDuration(ms: number | null | undefined): string {
  if (!isNum(ms) || ms < 0) return "-";
  if (ms === 0) return "0 ms";
  if (ms < 1) return "<1 ms";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  if (ms < 60_000) {
    return `${(ms / 1000).toFixed(1)} s`;
  }
  const totalSeconds = Math.round(ms / 1000);
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  if (hours > 0) return `${hours} h ${minutes} min`;
  return `${minutes} min ${seconds} s`;
}

/** 时间轴刻度：0 / 5s / 1m20s，比 formatDuration 更紧凑 */
export function formatOffset(ms: number): string {
  if (!isNum(ms) || ms <= 0) return "0";
  if (ms < 1000) return `${Math.round(ms)}ms`;
  if (ms < 60_000) {
    const seconds = ms / 1000;
    return `${Number.isInteger(seconds) ? seconds : seconds.toFixed(1)}s`;
  }
  const minutes = Math.floor(ms / 60_000);
  const seconds = Math.round((ms % 60_000) / 1000);
  return seconds > 0 ? `${minutes}m${seconds}s` : `${minutes}m`;
}

/** 美元成本：$1.23 / $0.0001 / <$0.000001；接受 Decimal 序列化后的字符串 */
export function formatCost(value: number | string | null | undefined): string {
  const n = toNum(value);
  if (n === null) return "-";
  const abs = Math.abs(n);
  if (abs === 0) return "$0";
  if (abs < 0.000001) return n > 0 ? "<$0.000001" : ">-$0.000001";
  const decimals = abs >= 1 ? 2 : abs >= 0.01 ? 4 : 6;
  const fixed = n.toFixed(decimals);
  const trimmed = fixed.replace(/0+$/, "").replace(/\.$/, "");
  return `$${trimmed}`;
}

function pad(n: number): string {
  return String(n).padStart(2, "0");
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "-";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(
    d.getHours()
  )}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "-";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

/** 相对时间：刚刚 / 3 分钟前 / 2 天前；超过 30 天退回日期 */
export function formatRelativeTime(iso: string | null | undefined): string {
  if (!iso) return "-";
  const t = new Date(iso).getTime();
  if (Number.isNaN(t)) return iso;
  const diff = t - Date.now();
  const abs = Math.abs(diff);
  if (abs < 45_000) return translate("刚刚");
  if (abs < 3_600_000) return relativeFormatter().format(Math.round(diff / 60_000), "minute");
  if (abs < 86_400_000) return relativeFormatter().format(Math.round(diff / 3_600_000), "hour");
  if (abs < 30 * 86_400_000) return relativeFormatter().format(Math.round(diff / 86_400_000), "day");
  return formatDate(iso);
}

/** JSON / 任意值 → 可展示文本；字符串原样返回，对象格式化缩进 */
export function stringifyValue(value: unknown): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "string") return value;
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}
