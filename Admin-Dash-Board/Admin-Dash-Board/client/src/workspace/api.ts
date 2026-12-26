import { useState, useEffect } from "react";
export type Session = {
  user: string | null;
  enabled: boolean;
  recovery?: string;
};
export type Source = {
  synthetic?: boolean;
  id: string;
  name: string;
  rows: number;
};
export type Column = {
  name: string;
  role: "category" | "measure" | "date" | "identifier" | "text";
  missing: number;
  distinct: number;
  examples: string[];
  min?: number;
  max?: number;
  mean?: number;
  unit?: string;
};
export type Profile = {
  columns: Column[];
  rows: number;
  duplicates: number;
  defaultPlan: Plan;
  suggestions: string[];
};
export type Filter = {
  column: string;
  op: "eq" | "ne" | "gt" | "lt" | "contains" | "missing";
  value: string;
};
export const ops = {
  count: "Row count",
  sum: "Total",
  mean: "Average",
  median: "Median",
  min: "Minimum",
  max: "Maximum",
  distinct: "Distinct",
  outliers: "Outliers",
};
export type Plan = {
  op: keyof typeof ops;
  measure: string | null;
  group: string | null;
  grain: "day" | "month" | "year";
  sort: "asc" | "desc" | "natural";
  limit: number;
  filters: Filter[];
};
export type Analysis = {
  plan: Plan;
  points: { label: string; value: number | null }[];
  title: string;
  answer: string;
  calculation: string;
  partial?: { grain: string; last: string } | null;
  matched: number;
  used: number;
  chart: "number" | "line" | "bar";
  notes: string[];
};
export type Saved = { id: string; title: string; plan: Plan };
export const label = (s: string) => s.replaceAll("_", " ");
export const num = (
  x: number | null | undefined,
  unit = "",
  compact = false,
) => {
  if (x == null) return "—";
  const n =
    x !== 0 && Math.abs(x) < 1e-7
      ? x.toExponential(5)
      : x.toLocaleString(
          "en-US",
          compact
            ? { notation: "compact", maximumSignificantDigits: 4 }
            : { maximumFractionDigits: Math.abs(x) < 0.001 ? 10 : 4 },
        );
  return unit === "%" ? n + "%" : unit + n;
};
export function title({ plan: p }: Analysis, cols: Column[]) {
  const date = cols.some((c) => c.name === p.group && c.role === "date");
  return [
    ops[p.op],
    p.measure && label(p.measure),
    p.group && "by " + (date ? p.grain : label(p.group)),
  ]
    .filter(Boolean)
    .join(" ");
}
export const path = (id: string) => "/datasets/" + encodeURIComponent(id);
export const errorText = (e: unknown) =>
  e instanceof Error ? e.message : "Unable to complete this request.";
export async function api<T = void>(
  url: string,
  data?: unknown,
  signal?: AbortSignal,
  method = data === undefined ? "GET" : "POST",
): Promise<T> {
  const form = data instanceof FormData;
  const timeout = AbortSignal.timeout(25000);
  const response = await fetch("/api" + url, {
    method,
    signal: signal ? AbortSignal.any([timeout, signal]) : timeout,
    cache: "no-store",
    headers: {
      "X-Artha": "1",
      ...(!form && data !== undefined
        ? { "Content-Type": "application/json" }
        : {}),
    },
    body: form ? data : JSON.stringify(data),
  });
  if (response.status === 204) return undefined as T;
  const body = await response.json().catch(() => null);
  if (
    response.status === 401 &&
    !["/login", "/register", "/recover"].includes(url)
  )
    window.dispatchEvent(new Event("signed-out"));
  if (!response.ok || !body)
    throw Error(
      typeof body?.detail === "string"
        ? body.detail
        : response.status === 422
          ? "Check the supplied values and try again."
          : "The workspace service is unavailable. Please try again.",
    );
  return body;
}
export function useRead<T>(url: string) {
  const [data, set] = useState<{ url: string; value?: T; error?: string }>();
  const [revision, retry] = useState(0);
  useEffect(() => {
    const c = new AbortController();
    set(undefined);
    if (!url) return;
    api<T>(url, undefined, c.signal)
      .then((value) => {
        if (!c.signal.aborted) set({ url, value });
      })
      .catch((e) => {
        if (!c.signal.aborted) set({ url, error: errorText(e) });
      });
    return () => c.abort();
  }, [url, revision]);
  return {
    ...(data?.url === url ? data : {}),
    retry: () => retry((n) => n + 1),
  };
}
export function download(
  a: Analysis,
  source: Source,
  unit: string,
  format: "csv" | "json",
) {
  const safe = (v: string) =>
    '"' +
    (/^[\s\u0000-\u001f]*[=+@\-＝＋－＠]|^[\t\r\n]/u.test(v) ? "'" : "") +
    v.replaceAll('"', '""') +
    '"';
  const csv = [
    [
      safe(a.plan.group || "Result"),
      safe(a.title + (unit ? " (" + unit + ")" : "")),
    ],
    ...a.points.map((p) => [safe(p.label), p.value ?? ""]),
  ]
    .map((row) => row.join(","))
    .join("\r\n");
  const body =
    format === "csv"
      ? "\ufeff" + csv
      : JSON.stringify({ source, unit, ...a }, null, 2);
  const href = URL.createObjectURL(
    new Blob([body], {
      type: format === "csv" ? "text/csv;charset=utf-8" : "application/json",
    }),
  );
  const link = document.createElement("a");
  link.href = href;
  link.download = "artha-analysis." + format;
  link.click();
  setTimeout(() => URL.revokeObjectURL(href), 5000);
}
