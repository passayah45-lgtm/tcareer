import axios, { AxiosInstance, AxiosError } from "axios";

// Only browser traffic uses the reverse proxy. Server-side requests need an absolute URL.
export const API_URL = typeof window !== "undefined" && process.env.NEXT_PUBLIC_SAME_ORIGIN_API === "1"
  ? "/api/v1"
  : process.env.NEXT_PUBLIC_API_URL ||
    (process.env.NODE_ENV === "development" ? "http://localhost:8000/api/v1" : "/api/v1");
const AUTH_CSRF_COOKIE_NAME = "tcareer_csrf";
export const LOGIN_PATH = "/auth/login/";

let accessToken: string | null = null;
let refreshPromise: Promise<string> | null = null;

export function setAccessToken(token: string | null) {
  accessToken = token;
}

export function getAccessToken(): string | null {
  return currentSession(generation) && !signingOut ? accessToken : null;
}

export function getCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const value = document.cookie
    .split("; ")
    .find((row) => row.startsWith(`${name}=`))
    ?.split("=")
    .slice(1)
    .join("=");
  return value ? decodeURIComponent(value) : null;
}

export function getAuthCsrfHeader(): Record<string, string> {
  const csrfToken = getCookie(AUTH_CSRF_COOKIE_NAME);
  return csrfToken ? { "X-CSRFToken": csrfToken } : {};
}

export const SESSION_EVENT = "tcareer.session-change";
const marker = () => typeof window === "undefined" ? null : window.localStorage.getItem(SESSION_EVENT);
let observed = marker();
let generation = 0;
let signingOut = false;
export const sessionGeneration = () => generation;
export const currentSession = (value: number) => value === generation && observed === marker();
const changed = () => new axios.CanceledError("Session changed");

function announce(state: "in" | "out") {
  generation++;
  observed = state + ":" + crypto.randomUUID();
  localStorage.setItem(SESSION_EVENT, observed);
  for (const key of ["tcareer_enterprise_org_id", "tcareer_recruiter_org_id", "onboarding_completed"]) localStorage.removeItem(key);
}

// Serialize cookie writers across tabs as well as fencing late JavaScript responses.
let localWriter: Promise<unknown> = Promise.resolve();
async function cookieOperation<T>(work: () => Promise<T>): Promise<T> {
  if (typeof navigator !== "undefined" && navigator.locks) return await navigator.locks.request(SESSION_EVENT, work);
  const next = localWriter.then(work);
  localWriter = next.catch(() => {});
  return next;
}

function sessionIdentity(token: string) {
  // Only an equality check for replay. Django verifies the signature and all claims.
  const payload = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
  return JSON.parse(atob(payload)) as { user_id: string; sid?: string };
}

export function signInOperation<T extends { access: string } | { role_required: true }>(work: () => Promise<T>) {
  return cookieOperation(async () => {
    const data = await work();
    // A verified Google identity is not a session until registration completes.
    if ("role_required" in data) return data;
    announce("in");
    setAccessToken(data.access);
    return data;
  });
}

async function requestRefresh() {
  const res = await axios.post(API_URL + "/auth/token/refresh/", {}, {
    withCredentials: true, headers: getAuthCsrfHeader(), timeout: 15000,
  });
  const token = res.data.data?.access ?? res.data.access;
  if (typeof token !== "string" || !token) throw new Error("Sign in again.");
  if (accessToken) {
    const before = sessionIdentity(accessToken), after = sessionIdentity(token);
    if (before.user_id !== after.user_id || (before.sid && before.sid !== after.sid)) {
      throw changed();
    }
  }
  return token;
}

export function refreshAccessToken(): Promise<string> {
  const at = generation;
  if (signingOut || !currentSession(at) || observed?.startsWith("out:")) return Promise.reject(changed());
  if (!refreshPromise) {
    const pending = cookieOperation(async () => {
      if (signingOut || !currentSession(at)) throw changed();
      const token = await requestRefresh();
      if (signingOut || !currentSession(at)) throw changed();
      setAccessToken(token);
      return token;
    }).finally(() => { if (refreshPromise === pending) refreshPromise = null; });
    refreshPromise = pending;
  }
  return refreshPromise;
}

export async function endSession() {
  if (signingOut) throw changed();
  signingOut = true;
  const at = ++generation;
  try {
    await cookieOperation(async () => {
      if (!currentSession(at)) throw changed();
      const send = () => axios.post(API_URL + "/auth/logout/", {}, {
        headers: { ...getAuthCsrfHeader(), Authorization: "Bearer " + accessToken },
        withCredentials: true, timeout: 15000,
      });
      try { await send(); }
      catch (err) {
        if (!axios.isAxiosError(err) || err.response?.status !== 401 || !currentSession(at)) throw err;
        const token = await requestRefresh();
        if (!currentSession(at)) throw changed();
        setAccessToken(token);
        await send();
      }
      setAccessToken(null);
      announce("out");
    });
  } finally { signingOut = false; }
}

const api: AxiosInstance = axios.create({
  baseURL: API_URL, withCredentials: true, headers: { "Content-Type": "application/json" }, timeout: 30000,
});

type ScopedConfig = NonNullable<AxiosError["config"]> & { generation?: number; _retry?: boolean };
const authEntry = (url?: string) => [LOGIN_PATH, "/auth/register/", "/auth/google/"].includes(url ?? "");

api.interceptors.request.use((config: ScopedConfig) => {
  config.generation ??= generation;
  if (!currentSession(config.generation) || signingOut) throw changed();
  if (accessToken && !authEntry(config.url)) config.headers.Authorization = "Bearer " + accessToken;
  return config;
}, (error: unknown) => { throw error; }, { synchronous: true });

api.interceptors.response.use(response => {
  if (!currentSession((response.config as ScopedConfig).generation!)) throw changed();
  return response;
}, async (error: AxiosError) => {
  const original = error.config as ScopedConfig | undefined;
  if (!original) throw error;
  const at = original.generation!;
  if (!currentSession(at) || signingOut) throw changed();
  if (authEntry(original.url) || error.response?.status !== 401 || original._retry) throw error;
  original._retry = true;
  try {
    await refreshAccessToken();
  } catch (err) {
    const english = original.url?.startsWith("/english/") || original.url?.startsWith("/learning/") || original.url === "/profiles/me/languages/en/";
    const refreshStatus = axios.isAxiosError(err) ? err.response?.status : undefined;
    if (english && axios.isAxiosError(err) && (!refreshStatus || refreshStatus >= 500 || refreshStatus === 429)) throw err;
    if (currentSession(at) && !signingOut && typeof window !== "undefined" && window.location.pathname !== "/login") {
      setAccessToken(null);
      const expired = english && (refreshStatus === 401 || refreshStatus === 400);
      window.location.replace(expired ? "/login?reason=session-ended&next=" + encodeURIComponent(window.location.pathname) : "/login");
    }
    throw err;
  }
  if (!currentSession(at)) throw changed();
  return api(original);
});

export default api;
