import { useEffect, useState } from "react";
import { ArrowUpRight, RefreshCw, Download, Printer } from "lucide-react";
import {
  api,
  path,
  num,
  title,
  Analysis,
  Source,
  Profile,
  Filter,
  errorText,
} from "./api";
import { Chart } from "./Chart";

type Brief = {
  rows: number;
  cells: number;
  missing: number;
  duplicates: number;
  scanned: number;
  findings: {
    kind: string;
    text: string;
    result?: Analysis;
    column?: string;
  }[];
  metrics: Analysis[];
  charts: Analysis[];
  warnings: string[];
  filters: Filter[];
};
export type Tool = "board" | "scenario" | "forecast" | "report";
export type Intent = { action: Tool; measure?: string; percent?: number };
type Case = { percent: number; value: number; delta: number };
type Scenario = {
  baseline: Analysis;
  selected: Case;
  sensitivity: Case[];
  unit: string;
  formula: string;
  limitation: string;
};
type Point = { label: string; value: number };
type Projection = {
  warning: string;
  measure: string;
  aggregation: string;
  calendar: string;
  model: string;
  unit: string;
  tested: number;
  mae: number;
  benchmark: number;
  periods: number;
  first: string;
  excluded: number;
  history: Point[];
  forecast: (Point & { low: number; high: number })[];
  limitation: string;
};
const unit = (a: Analysis, p: Profile) =>
  p.columns.find((c) => c.name === a.plan.measure)?.unit || "";
const show = (v: number | null, u = "") =>
  num(v == null ? null : Math.abs(v) < 0.001 ? v : Number(v.toFixed(3)), u);
function usePost<T>(
  id: string,
  route: string,
  options: object,
  enabled = true,
) {
  const json = JSON.stringify(options);
  const [data, set] = useState<{ key: string; value?: T; error?: string }>(),
    [version, retry] = useState(0);
  const key = id + route + json + version;
  useEffect(() => {
    const c = new AbortController();
    if (enabled)
      api<T>(path(id) + "/" + route, JSON.parse(json), c.signal)
        .then((value) => {
          if (!c.signal.aborted) set({ key, value });
        })
        .catch((e) => {
          if (!c.signal.aborted) set({ key, error: errorText(e) });
        });
    return () => c.abort();
  }, [id, route, enabled, json, key]);
  return {
    ...(data?.key === key ? data : {}),
    retry: () => retry((x) => x + 1),
  };
}
export function useBrief(id: string, filters: Filter[], measure?: string) {
  return usePost<Brief>(id, "brief", { filters, measure });
}
type BriefState = ReturnType<typeof useBrief>;
export const scope = (b: Pick<Brief, "filters">) =>
  b.filters
    .map((f) =>
      [
        f.column,
        {
          eq: "=",
          ne: "≠",
          gt: ">",
          lt: "<",
          contains: "contains",
          missing: "is blank",
        }[f.op],
        f.value,
      ].join(" "),
    )
    .join(" and ") || "All records";
function sections(b: Brief, s: Source, p: Profile) {
  const top = b.findings.find((f) => f.kind === "Comparison");
  return [
    [
      "Executive summary",
      s.name +
        " · " +
        num(b.rows) +
        " of " +
        num(s.rows) +
        " rows · " +
        scope(b),
      ...b.metrics
        .slice(1)
        .map(
          (a) =>
            title(a, p.columns) + "  " + show(a.points[0].value, unit(a, p)),
        ),
    ],
    [
      "Highlights",
      ...b.charts.map((a) => title(a, p.columns) + " · " + a.answer),
      ...(b.charts.length ? [] : ["No supported grouping for this selection."]),
    ],
    [
      "Group comparisons",
      top?.text || "No distinct leader in the displayed ranked groups.",
    ],
    [
      "Concerns",
      num(b.missing) +
        " blank cells · " +
        num(b.duplicates) +
        " repeated rows · " +
        b.scanned +
        " measures screened",
      ...b.findings.filter((f) => f.kind !== "Comparison").map((f) => f.text),
      ...b.warnings,
      ...b.charts
        .filter((a) => a.partial)
        .map(
          (a) =>
            a.title +
            " includes a partial period through " +
            a.partial?.last +
            ".",
        ),
    ],
    [
      "Recommendations",
      ...(b.missing
        ? ["Check blank cells before using these figures in decisions."]
        : []),
      ...(b.duplicates
        ? ["Confirm whether repeated rows represent separate events."]
        : []),
      ...(b.findings.some((f) => f.kind === "Outlier")
        ? [
            "Inspect flagged observations against source records before excluding them.",
          ]
        : []),
      top
        ? "Compare group sizes and measurement coverage before attributing the observed gap to a cause."
        : "Check the reporting population and definitions before comparing periods.",
    ],
    [
      "Method",
      "The executive summary and overview charts use the selected filters. Pinned calculations retain their original filters, which can differ from this overview. Outliers use inclusive quartiles and 1.5 × IQR with at least eight observations. Rankings are descriptive.",
    ],
  ];
}
function exportBrief(b: Brief, s: Source, p: Profile, extra: Analysis[]) {
  const doc = document.implementation.createHTMLDocument("Artha • " + s.name);
  const append = (
    name: string,
    value: string,
    parent: HTMLElement = doc.body,
  ) => {
    const node = doc.createElement(name);
    node.textContent = value;
    parent.append(node);
    return node;
  };
  append("meta", "", doc.head).setAttribute("charset", "utf-8");
  append(
    "style",
    "body{max-width:780px;margin:5% auto;padding:22px;font:16px/1.55 system-ui;color:#292339}h2{border-top:1px solid #d9d3e6;padding-top:14px}small{color:#655577}table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:7px;border-bottom:1px solid #eae4f1}tr{break-inside:avoid}p{overflow-wrap:anywhere}h2,h3{break-after:avoid}",
    doc.head,
  );
  append(
    "small",
    "ARTHA   /   EXECUTIVE REPORT    •    " +
      new Date().toISOString().slice(0, 10),
  );
  append("h1", s.name);
  for (const [name, ...lines] of sections(b, s, p)) {
    append("h2", name);
    lines.forEach((line) => append("p", line));
  }
  for (const [i, a] of [...b.charts, ...extra].entries()) {
    append("h3", (i >= b.charts.length ? "Pinned • " : "") + a.title);
    append("p", a.calculation + " · " + num(a.used) + " of " + num(a.matched) + " matching rows used");
    if (i >= b.charts.length) {
      append("p", "Pinned calculation scope: " + scope({ ...b, filters: a.plan.filters }));
    }
    const table = append("table", ""),
      head = append("tr", "", table);
    append("th", a.plan.group || "Calculation", head);
    append("th", a.plan.op, head);
    a.points.forEach((x) => {
      const row = append("tr", "", table);
      append("td", x.label, row);
      append(
        "td",
        num(
          x.value,
          ["distinct", "count", "outliers"].includes(a.plan.op)
            ? ""
            : unit(a, p),
        ),
        row,
      );
    });
    a.notes.forEach((line) => append("p", line));
  }
  const url = URL.createObjectURL(
    new Blob(["<!doctype html>", doc.documentElement.outerHTML], {
      type: "text/html;charset=utf-8",
    }),
  );
  const anchor = document.createElement("a");
  anchor.download = "Artha-executive-report.html";
  anchor.href = url;
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}
export function Overview({
  report,
  source: s,
  profile: p,
  state,
  open,
  extra,
  focus,
  change,
  filters,
  reset,
}: {
  report: boolean;
  source: Source;
  profile: Profile;
  state: BriefState;
  open: (a: Analysis) => void;
  extra: Analysis[];
  focus: string;
  change: (x: string) => void;
  filters: Filter[];
  reset: () => void;
}) {
  const b = state.value;
  return (
    <section className="studio">
      <div className="row sectionHeading">
        <div>
          <span className="kicker">
            {report ? "EXECUTIVE REPORT" : "EXECUTIVE DASHBOARD"}
          </span>
          <h1>{report ? "Executive brief" : s.name}</h1>
        </div>
        <button
          disabled={!b}
          className="outline"
          onClick={() => b && exportBrief(b, s, p, extra)}
        >
          <Download />
          Download report
        </button>
        <button disabled={!b} aria-label="Print view" onClick={() => print()}>
          <Printer />
        </button>
      </div>
      <small>
        Downloads contain unencrypted results. Review before sharing.
      </small>
      <div className="row controls">
        <label>
          Focus
          <select value={focus} onChange={(e) => change(e.target.value)}>
            <option value="">Automatic</option>
            {p.columns
              .filter((c) => c.role === "measure")
              .map((c) => (
                <option key={c.name}>{c.name}</option>
              ))}
          </select>
        </label>
        <div>
          {b && scope(b)}{" "}
          <small>Filters follow the active ledger calculation.</small>
        </div>
        {filters.length > 0 && <button onClick={reset}>Clear filters</button>}
      </div>
      {state.error ? (
        <p role="alert">{state.error}</p>
      ) : !b ? (
        <p role="status">Scanning the selected rows…</p>
      ) : report ? (
        <div className="summary">
          {sections(b, s, p).map(([h, ...lines]) => (
            <section key={h}>
              <h2>{h}</h2>
              {lines.map((l, i) => (
                <p key={i}>{l}</p>
              ))}
            </section>
          ))}
        </div>
      ) : (
        <>
          <div className="metrics">
            {b.metrics.map((a) => (
              <button key={a.title} onClick={() => open(a)}>
                <small>{title(a, p.columns)}</small>
                <strong>{show(a.points[0].value, unit(a, p))}</strong>
              </button>
            ))}
          </div>
          <p className="health">
            {(100 - (100 * b.missing) / b.cells).toFixed(2)}% populated ·{" "}
            {num(b.missing)} empty cells · {num(b.duplicates)} repeated rows
          </p>
          <details className="detect">
            <summary>
              Anomaly Detective · {b.findings.length} findings · {b.scanned}{" "}
              measures scanned
            </summary>
            <div className="row">
              <h2>Anomaly Detective</h2>
              <button onClick={state.retry}>
                <RefreshCw /> Rescan
              </button>
            </div>
            <small>
              {b.scanned} measures screened · 1.5 × IQR · at least 8 values
            </small>
            {!b.findings.some((f) => f.kind === "Outlier") && (
              <p>
                {b.scanned
                  ? "No values outside the fences."
                  : "Insufficient numeric observations to screen."}
              </p>
            )}
            {b.findings.map((f, i) =>
              f.result ? (
                <button key={i} onClick={() => open(f.result!)}>
                  <b>{f.kind}</b>
                  {f.text}
                  <ArrowUpRight />
                </button>
              ) : (
                <p key={i}>
                  {f.kind} · {f.text}
                </p>
              ),
            )}
            {b.warnings.map((w, i) => (
              <p key={i}>{w}</p>
            ))}
          </details>
          {b.charts.map((a) => (
            <article key={a.title} className="boardPlot">
              <button onClick={() => open(a)}>
                {title(a, p.columns)} <ArrowUpRight />
              </button>
              <Chart a={a} unit={unit(a, p)} />
              <p>{a.answer}</p>
              {a.partial && (
                <small>* Partial period through {a.partial.last}</small>
              )}
            </article>
          ))}
        </>
      )}
    </section>
  );
}

export function Lab({
  id,
  profile: p,
  intent,
  filters,
}: {
  id: string;
  profile: Profile;
  intent: Intent;
  filters: Filter[];
}) {
  const ms = p.columns.filter((c) => c.role === "measure"),
    ds = p.columns.filter((c) => c.role === "date");
  const [m, choose] = useState(
    intent.measure || p.defaultPlan.measure || ms[0]?.name || "",
  );
  const [agg, setAgg] = useState(""),
    [pct, adjust] = useState(String(intent.percent ?? 10)),
    [date, setDate] = useState(ds[0]?.name || ""),
    [grain, period] = useState("day"),
    [h, setH] = useState(5);
  const future = intent.action === "forecast",
    options = { filters, measure: m, aggregation: agg || null };
  const scenario = usePost<Scenario>(
    id,
    "scenario",
    { ...options, percent: Number(pct) },
    !future && !!m && pct !== "",
  );
  const projection = usePost<Projection>(
    id,
    "forecast",
    { ...options, calendar: date, grain, horizon: h },
    future && !!date && !!m,
  );
  const r = scenario.value,
    f = projection.value;
  const error = future ? projection.error : scenario.error;
  return (
    <section className="studio lab">
      <span className="kicker">ANALYTICAL LAB</span>
      <h1>{future ? "Forecast" : "What-If Simulator"}</h1>
      <p>
        {filters.length
          ? filters.map((x) => [x.column, x.op, x.value].join(" ")).join(" · ")
          : "All rows in this dataset"}
      </p>
      {!ms.length ? (
        <p>Add a numeric measure in Schema to use this tool.</p>
      ) : future && !ds.length ? (
        <p>
          Forecasting requires a date column. Select another dataset or check
          the roles in Schema.
        </p>
      ) : (
        <>
          <div className="row controls">
            <label>
              Measure
              <select value={m} onChange={(e) => choose(e.target.value)}>
                {ms.map((c) => (
                  <option key={c.name}>{c.name}</option>
                ))}
              </select>
            </label>
            <label>
              Aggregation
              <select value={agg} onChange={(e) => setAgg(e.target.value)}>
                <option value="">Automatic</option>
                <option value="mean">Average</option>
                <option value="sum">Sum</option>
              </select>
            </label>
            {future ? (
              <>
                <label>
                  Time field
                  <select
                    value={date}
                    onChange={(e) => setDate(e.target.value)}
                  >
                    {ds.map((c) => (
                      <option key={c.name}>{c.name}</option>
                    ))}
                  </select>
                </label>
                <label>
                  Interval
                  <select
                    value={grain}
                    onChange={(e) => period(e.target.value)}
                  >
                    <option value="day">Daily</option>
                    <option value="month">Monthly</option>
                  </select>
                </label>
                <label>
                  Horizon
                  <select value={h} onChange={(e) => setH(+e.target.value)}>
                    {[1, 3, 5, 7, 12].map((n) => (
                      <option key={n}>{n}</option>
                    ))}
                  </select>
                </label>
              </>
            ) : (
              <label>
                Adjustment (%)
                <input
                  type="number"
                  min="-100"
                  max="500"
                  value={pct}
                  onChange={(e) => adjust(e.target.value)}
                />
              </label>
            )}
          </div>
          {error ? (
            <p role="alert">{error}</p>
          ) : future ? (
            f ? (
              <Forecast result={f} />
            ) : (
              <p>Checking history…</p>
            )
          ) : pct === "" ? (
            <p>Set the adjustment.</p>
          ) : r ? (
            <>
              <p>
                {r.baseline.calculation} · {num(r.baseline.used)} observations
              </p>
              <div className="metrics">
                {["Baseline", "Scenario", "Difference"].map((label, i) => (
                  <div key={label}>
                    <small>{label}</small>
                    <strong>
                      {show(
                        [
                          r.baseline.points[0].value,
                          r.selected.value,
                          r.selected.delta,
                        ][i],
                        r.unit,
                      )}
                    </strong>
                  </div>
                ))}
              </div>
              <h2>Sensitivity</h2>
              <div
                className="tableClip"
                role="region"
                aria-label="Scenario outcomes"
                tabIndex={0}
              >
                <table>
                  <thead>
                    <tr>
                      <th>Adjustment</th>
                      <th>Value</th>
                      <th>Difference</th>
                    </tr>
                  </thead>
                  <tbody>
                    {r.sensitivity.map((x) => (
                      <tr key={x.percent}>
                        <td>{show(x.percent)}%</td>
                        <td>{show(x.value, r.unit)}</td>
                        <td>{show(x.delta, r.unit)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <code>{r.formula}</code>
              <p>{r.limitation}</p>
            </>
          ) : (
            <p>Calculating…</p>
          )}
        </>
      )}
    </section>
  );
}
function Forecast({ result: f }: { result: Projection }) {
  const series = [...f.history, ...f.forecast];
  const all = series
    .map((p) => p.value)
    .concat(f.forecast.flatMap((p) => [p.low, p.high]));
  const low = Math.min(...all),
    range = Math.max(...all) - low || 1;
  const xy = (i: number, v: number) =>
    [
      12 + (i * 696) / (series.length - 1),
      213 - (195 * (v - low)) / range,
    ].join(",");
  const band = f.forecast
    .map((v, i) => xy(f.history.length + i, v.high))
    .concat(
      f.forecast.map((v, i) => xy(f.history.length + i, v.low)).reverse(),
    );
  return (
    <>
      <h2>
        {f.model} · {f.measure}
      </h2>
      <p>Statistical projection · {f.forecast.length} future periods</p>
      <p>
        {f.aggregation} by {f.calendar} · {f.periods} periods from {f.first} ·{" "}
        {f.excluded} excluded rows
      </p>
      {f.warning && <p className="alert">{f.warning}</p>}
      <figure>
        <div className="axis">{show(low + range, f.unit)} · upper extent</div>
        <svg
          role="img"
          aria-label={"Historical trend and future estimates for " + f.measure}
          viewBox="0 0 720 230"
        >
          <polygon fill="#dcd2f6" points={band.join(" ")} />
          <polyline
            fill="none"
            stroke="#38344c"
            strokeWidth="2.5"
            points={f.history.map((p, i) => xy(i, p.value)).join(" ")}
          />
          <polyline
            strokeDasharray="6 4"
            stroke="#7052b4"
            strokeWidth="3"
            fill="none"
            points={series
              .map((p, i) => xy(i, p.value))
              .slice(f.history.length - 1)
              .join(" ")}
          />
          {series.map((p, i) => {
            const [cx, cy] = xy(i, p.value).split(",");
            return (
              <circle
                key={i}
                cx={cx}
                cy={cy}
                r={3}
                fill={i < f.history.length ? "#38344c" : "#7052b4"}
              >
                <title>{p.label + " · " + show(p.value, f.unit)}</title>
              </circle>
            );
          })}
        </svg>
        <div className="axis">{show(low, f.unit)} · lower extent</div>
        <figcaption>
          Observed from {f.history[0].label} through {f.history.at(-1)?.label} ·
          Dashed projection · 95% band
        </figcaption>
      </figure>
      <h2>Rolling backtest</h2>
      <p>
        Mean absolute error {show(f.mae, f.unit)} across {f.tested} held-out
        periods. Last-value baseline {show(f.benchmark, f.unit)}. One-step
        errors only.{" "}
        {f.mae === f.benchmark
          ? "No measured gain over carrying the last observation forward."
          : ""}
      </p>
      <div
        className="tableClip"
        role="region"
        aria-label="Prediction intervals"
        tabIndex={0}
      >
        <table>
          <thead>
            <tr>
              <th>Period</th>
              <th>Estimate</th>
              <th>Lower 95%</th>
              <th>Upper 95%</th>
            </tr>
          </thead>
          <tbody>
            {f.forecast.map((v) => (
              <tr key={v.label}>
                <td>{v.label}</td>
                <td>{show(v.value, f.unit)}</td>
                <td>{show(v.low, f.unit)}</td>
                <td>{show(v.high, f.unit)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>{f.limitation}</p>
    </>
  );
}
