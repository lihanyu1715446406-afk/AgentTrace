import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import type { Locale, LocaleOption } from "./locales";
import {
  DEFAULT_LOCALE,
  LOCALES,
  isLocale,
  matchLocale,
} from "./locales";
import { DICTIONARIES } from "./messages";

const STORAGE_KEY = "agenttrace_locale";

/** 全局当前语言：供非 React 上下文的格式化工具（相对时间、数字等）读取 */
let globalLocale: Locale = DEFAULT_LOCALE;

export function getGlobalLocale(): Locale {
  return globalLocale;
}

/** 当前语言对应的 Intl 格式化标签 */
export function getIntlLocale(): string {
  return localeOption(globalLocale).intl;
}

export function localeOption(locale: Locale): LocaleOption {
  return LOCALES.find((item) => item.code === locale) ?? LOCALES[0];
}

/** 优先读取用户上次选择；否则按浏览器语言匹配；都不支持时用简体中文 */
function readInitialLocale(): Locale {
  try {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    if (isLocale(stored)) return stored;
  } catch {
    // 隐私模式或存储被禁用时静默回退
  }
  try {
    const candidates = navigator.languages?.length
      ? navigator.languages
      : [navigator.language];
    for (const tag of candidates) {
      const matched = matchLocale(tag);
      if (matched) return matched;
    }
  } catch {
    // 某些环境不提供 navigator.languages
  }
  return DEFAULT_LOCALE;
}

const PARAM_RE = /\{(\w+)\}/g;

/**
 * 翻译中文原文。译文缺失时直接返回中文原文，保证界面永远有可读文案。
 * 支持 {name} 形式的参数插值。
 */
export function translate(
  key: string,
  params?: Record<string, string | number>
): string {
  const locale = globalLocale;
  const text =
    locale === "zh-CN"
      ? key
      : DICTIONARIES[locale][key] ?? key;
  if (!params) return text;
  return text.replace(PARAM_RE, (match, name: string) =>
    params[name] === undefined ? match : String(params[name])
  );
}

interface I18nContextValue {
  locale: Locale;
  option: LocaleOption;
  setLocale: (locale: Locale) => void;
  t: (key: string, params?: Record<string, string | number>) => string;
}

const I18nContext = createContext<I18nContextValue | null>(null);

export function I18nProvider({ children }: { children: ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>(readInitialLocale);

  // 在子组件渲染前同步全局语言，保证 format.ts 等工具拿到最新值
  globalLocale = locale;

  useEffect(() => {
    document.documentElement.lang = locale;
    document.title = translate("AgentTrace 控制台");
    try {
      window.localStorage.setItem(STORAGE_KEY, locale);
    } catch {
      // 写不进去不影响本次会话
    }
  }, [locale]);

  const setLocale = useCallback((next: Locale) => {
    if (isLocale(next)) setLocaleState(next);
  }, []);

  const t = useCallback(
    (key: string, params?: Record<string, string | number>) =>
      translate(key, params),
    [locale]
  );

  const value = useMemo<I18nContextValue>(
    () => ({ locale, option: localeOption(locale), setLocale, t }),
    [locale, setLocale, t]
  );

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nContextValue {
  const ctx = useContext(I18nContext);
  if (!ctx) {
    throw new Error("useI18n 必须在 I18nProvider 内使用");
  }
  return ctx;
}

export type { Locale, LocaleOption };
export { LOCALES, DEFAULT_LOCALE, isLocale, matchLocale };
