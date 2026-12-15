// 极简 fetch 封装：统一 API 基地址、错误处理与 JSON 解析。

// 同源部署时统一走 /api 前缀（Vite dev proxy / nginx 反向代理负责转发并去掉前缀），
// 这样 SPA 路由（/traces、/evaluation 等）与后端 API 不会互相抢路径。
// 前后端跨域部署时可设 VITE_API_BASE=http://<backend-host>:8000 直连后端。
import { getApiKey, getProjectId } from "../apiKey";

const API_BASE: string = import.meta.env.VITE_API_BASE || "/api";

function requestUrl(path: string): string {
  const separator = path.includes("?") ? "&" : "?";
  const projectId = getProjectId();
  return projectId && !new URLSearchParams(path.split("?")[1] ?? "").has("project_id")
    ? `${API_BASE}${path}${separator}project_id=${encodeURIComponent(projectId)}`
    : `${API_BASE}${path}`;
}

function requestHeaders(headers?: HeadersInit): Headers {
  const result = new Headers(headers);
  const apiKey = getApiKey();
  if (apiKey) result.set("X-API-Key", apiKey);
  return result;
}

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

/** 供下载/新窗口打开等场景拼出完整 API 地址 */
export function apiUrl(path: string): string {
  return `${API_BASE}${path}`;
}

async function parseError(resp: Response): Promise<never> {
  let detail = resp.statusText;
  try {
    const text = await resp.text();
    if (text) {
      // FastAPI 错误体通常是 {"detail": "..."}，取出可读信息而不是整段 JSON
      try {
        const data = JSON.parse(text) as { detail?: unknown };
        detail = typeof data.detail === "string" ? data.detail : text;
      } catch {
        detail = text;
      }
    }
  } catch {
    // 忽略响应体读取失败
  }
  throw new ApiError(resp.status, `${resp.status} ${detail}`.trim());
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(requestUrl(path), {
    ...init,
    headers: requestHeaders(init?.headers),
  });
  if (!resp.ok) await parseError(resp);
  if (resp.status === 204) return undefined as T;
  const text = await resp.text();
  return (text ? JSON.parse(text) : undefined) as T;
}

export async function apiDownload(path: string, filename: string): Promise<void> {
  const resp = await fetch(requestUrl(path), { headers: requestHeaders() });
  if (!resp.ok) await parseError(resp);
  const url = URL.createObjectURL(await resp.blob());
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export async function apiGet<T>(
  path: string,
  headers?: Record<string, string>
): Promise<T> {
  return request<T>(path, { headers });
}

export async function apiPost<T>(
  path: string,
  body: unknown,
  headers?: Record<string, string>
): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...headers },
    body: JSON.stringify(body),
  });
}

export async function apiPatch<T>(
  path: string,
  body: unknown,
  headers?: Record<string, string>
): Promise<T> {
  return request<T>(path, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", ...headers },
    body: JSON.stringify(body),
  });
}

export async function apiDelete(
  path: string,
  headers?: Record<string, string>
): Promise<void> {
  await request<void>(path, { method: "DELETE", headers });
}
