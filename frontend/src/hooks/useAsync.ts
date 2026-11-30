import { useCallback, useEffect, useRef, useState } from "react";

export interface AsyncState<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
  reload: () => void;
}

// 拉取一次异步数据的轻量 Hook：暴露 data / loading / error / reload。
// enabled=false 时不发请求（例如缺少项目 API Key），deps 变化会自动重拉；
// 内部用请求序号丢弃过期响应，避免快速切换项目时旧数据覆盖新数据。
export function useAsync<T>(
  fn: () => Promise<T>,
  deps: unknown[] = [],
  options: { enabled?: boolean } = {}
): AsyncState<T> {
  const { enabled = true } = options;
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState<boolean>(enabled);
  const [error, setError] = useState<string | null>(null);

  const fnRef = useRef(fn);
  fnRef.current = fn;
  const requestId = useRef(0);

  const load = useCallback(() => {
    const id = ++requestId.current;
    if (!enabled) {
      setData(null);
      setError(null);
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    fnRef
      .current()
      .then((d) => {
        if (id === requestId.current) setData(d);
      })
      .catch((e: unknown) => {
        if (id === requestId.current) {
          setError(e instanceof Error ? e.message : String(e));
        }
      })
      .finally(() => {
        if (id === requestId.current) setLoading(false);
      });
  }, [enabled]);

  useEffect(() => {
    load();
    // 卸载或依赖变化时让旧请求的响应失效，避免对已卸载组件 setState。
    return () => {
      requestId.current += 1;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load, ...deps]);

  return { data, loading, error, reload: load };
}
