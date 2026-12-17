// 各语言翻译表：key 为中文原文（源语言），value 为目标语言译文。
// 以中文原文为 key 便于回溯界面文案；缺失译文时自动回退显示中文原文，不会出现空白。
import type { Locale } from "../locales";
import { enUS } from "./en-US";
import { jaJP } from "./ja-JP";
import { koKR } from "./ko-KR";

export type Messages = Record<string, string>;

export const DICTIONARIES: Record<Exclude<Locale, "zh-CN">, Messages> = {
  "en-US": enUS,
  "ja-JP": jaJP,
  "ko-KR": koKR,
};
