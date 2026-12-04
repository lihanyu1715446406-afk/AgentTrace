import { useCallback } from "react";
import { useSearchParams } from "react-router-dom";

/** URL 是筛选的唯一真源，支持刷新、分享和浏览器前进/后退。 */
export function useUrlState() {
  const [params, setParams] = useSearchParams();
  const update = useCallback((values: Record<string, string | undefined>) => {
    setParams((current) => {
      const next = new URLSearchParams(current);
      for (const [key, value] of Object.entries(values)) {
        if (value === undefined) next.delete(key);
        else next.set(key, value);
      }
      return next;
    }, { replace: true });
  }, [setParams]);
  return { params, update };
}
