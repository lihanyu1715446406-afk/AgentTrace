// 支持的界面语言：简体中文、美式英语、日语、韩语。
// 语言显示名始终使用该语言自身的写法，方便用户在任意当前界面下找到自己的母语。

export type Locale = "zh-CN" | "en-US" | "ja-JP" | "ko-KR";

export interface LocaleOption {
  code: Locale;
  /** 该语言自己的名称 */
  nativeName: string;
  /** 当前界面语言下的名称（由 i18n 字典翻译，zh-CN 为自身） */
  label: string;
  /** 短标签，用于窄屏按钮 */
  short: string;
  /** BCP 47 标签，用于 Intl 格式化 */
  intl: string;
}

export const LOCALES: LocaleOption[] = [
  { code: "zh-CN", nativeName: "简体中文", label: "简体中文", short: "中", intl: "zh-CN" },
  { code: "en-US", nativeName: "English (US)", label: "美式英语", short: "EN", intl: "en-US" },
  { code: "ja-JP", nativeName: "日本語", label: "日语", short: "日", intl: "ja-JP" },
  { code: "ko-KR", nativeName: "한국어", label: "韩语", short: "한", intl: "ko-KR" },
];

export const DEFAULT_LOCALE: Locale = "zh-CN";

export function isLocale(value: unknown): value is Locale {
  return typeof value === "string" && LOCALES.some((item) => item.code === value);
}

/** 把任意 BCP 47 标签归一到受支持的语言；无法识别时返回 null */
export function matchLocale(tag: string): Locale | null {
  const lower = tag.toLowerCase();
  if (lower.startsWith("zh")) return "zh-CN";
  if (lower.startsWith("en")) return "en-US";
  if (lower.startsWith("ja")) return "ja-JP";
  if (lower.startsWith("ko")) return "ko-KR";
  return null;
}
