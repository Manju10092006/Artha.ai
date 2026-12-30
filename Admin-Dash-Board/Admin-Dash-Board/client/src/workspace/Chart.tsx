import { useId, useRef, useEffect, useState } from "react";
import {
  ChartNoAxesColumn,
  ChartLine,
  Table2,
  Maximize2,
  Minimize2,
} from "lucide-react";
import { Analysis, num, ops, label } from "./api";

function period(s: string) {
  const yearMonth = /^(\d{4})-(\d{2})$/.exec(s);
  return yearMonth
    ? [
        "Jan",
        "Feb",
        "Mar",
        "Apr",
        "May",
        "Jun",
        "Jul",
        "Aug",
        "Sep",
        "Oct",
        "Nov",
        "Dec",
      ][Number(yearMonth[2]) - 1] +
        " ’" +
        yearMonth[1].slice(-2)
    : s;
}
export function Chart({ a, unit }: { a: Analysis; unit: string }) {
  const [type, set] = useState<"line" | "bar" | "number" | "table">(a.chart);
  const [wide, expand] = useState(false);
  const p = a.plan,
    metric = ops[p.op] + (p.measure ? " " + label(p.measure) : "");
  return (
    <section
      className={"plot " + (wide ? "tall" : "")}
      aria-label="Visualization"
    >
      <div className="row">
        <span className="legend">
          <i />
          {metric}
          {unit && " (" + unit + ")"}
        </span>
        <div className="switch">
          {a.chart === "line" && (
            <button
              onClick={() => set("line")}
              aria-label="Line chart"
              aria-pressed={type === "line"}
            >
              <ChartLine />
            </button>
          )}
          {a.chart !== "number" && (
            <button
              onClick={() => set("bar")}
              aria-label="Bar chart"
              aria-pressed={type === "bar"}
            >
              <ChartNoAxesColumn />
            </button>
          )}
          {a.chart === "number" && (
            <button
              aria-pressed={type === "number"}
              onClick={() => set("number")}
            >
              Value
            </button>
          )}
          <button
            onClick={() => set("table")}
            aria-label="Result table"
            aria-pressed={type === "table"}
          >
            <Table2 />
          </button>
        </div>
        {a.chart !== "number" && (
          <button
            aria-label={wide ? "Shrink chart" : "Enlarge chart"}
            onClick={() => expand(!wide)}
          >
            {wide ? <Minimize2 /> : <Maximize2 />}
          </button>
        )}
      </div>
      {type === "number" ? (
        <h2 className="big">{num(a.points[0].value, unit)}</h2>
      ) : type === "table" ? (
        <div
          className="scroll result"
          tabIndex={0}
          role="region"
          aria-label="Results"
        >
          <table>
            <thead>
              <tr>
                <th>{p.group || "Result"}</th>
                <th>{metric}</th>
              </tr>
            </thead>
            <tbody>
              {a.points.map((v, i) => (
                <tr key={i}>
                  <td>{v.label}</td>
                  <td>{num(v.value, unit)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : type === "bar" ? (
        <Bars a={a} unit={unit} />
      ) : (
        <Trend a={a} unit={unit} />
      )}
    </section>
  );
}

function Bars({ a, unit }: { a: Analysis; unit: string }) {
  const values = a.points.map((p) => p.value ?? 0);
  const min = Math.min(0, ...values),
    max = Math.max(0, ...values);
  const ratio = (v: number) => (100 * v) / (max - min || 1);
  return (
    <div
      className="bars result"
      role="region"
      tabIndex={0}
      aria-label="Values by group"
    >
      {a.points.map(({ label, value }, i) => (
        <div className="bar" key={i}>
          <span>{label}</span>
          <div>
            <i
              style={{
                left: ratio(Math.min(value ?? 0, 0) - min) + "%",
                width: ratio(Math.abs(value ?? 0)) + "%",
                background: (value ?? 0) < 0 ? "#675d80" : undefined,
              }}
            />
            <b style={{ left: ratio(-min) + "%" }} />
          </div>
          <strong>{value===null?"No value":num(value, unit)}</strong>
        </div>
      ))}
    </div>
  );
}
function Trend({ a, unit }: { a: Analysis; unit: string }) {
  const fill = useId();
  const el = useRef<HTMLDivElement>(null);
  const [rect, resize] = useState({ width: 720, height: 305 }),
    [cursor, point] = useState<number | null>(null);
  useEffect(() => {
    const ob = new ResizeObserver(([r]) => resize(r.contentRect));
    ob.observe(el.current!);
    return () => ob.disconnect();
  }, []);
  const values = a.points.map((p) => p.value!);
  const hi = Math.max(...values),
    lo = Math.min(...values);
  const range = hi - lo || Math.abs(hi) * 0.1 || 1;
  const decimals = Math.floor(Math.log10(range / 4));
  const step =
    ([1, 2, 2.5, 5, 10].find((m) => m * 10 ** decimals >= range / 5) ?? 10) *
    10 ** decimals;
  let min = Math.floor(lo / step) * step,
    max = Math.ceil(hi / step) * step;
  if (min === max) {
    min -= step;
    max += step;
  }
  if (min > 0 && min <= step) min = 0;
  const ticks = Array.from(
    { length: Math.round((max - min) / step) + 1 },
    (_, i) => min + i * step,
  );
  const format = (v: number) => num(Number(v.toPrecision(12)), unit, true);
  const labels = ticks.map(format);
  const compact =
    new Set(labels).size === ticks.length && Math.abs(step) > 0.00001;
  const axis = compact ? labels : ticks.map((t) => t.toExponential(4));
  const left = Math.min(
    rect.width * 0.35,
    Math.max(...axis.map((l) => l.length)) * 7 + 18,
  );
  const right = Math.max(
      left + 1,
      rect.width - (a.plan.grain === "day" ? 36 : 25),
    ),
    floor = rect.height - 34;
  const x = (i: number) => left + ((right - left) * i) / (values.length - 1);
  const y = (v: number) => floor - ((v - min) / (max - min)) * (floor - 14);
  const lastPartial = a.partial?.last.startsWith(a.points[values.length-1].label);
  const line = values
    .map((v, i) => (i === 0 ? "M" : "L") + x(i) + " " + y(v))
    .join(" ");
  const stride = Math.max(
    1,
    Math.ceil(
      ((values.length - 1) * (a.plan.grain === "day" ? 89 : 62)) /
        (right - left),
    ),
  );
  const active = cursor === null ? null : a.points[cursor];
  return (
    <div
      className="trend"
      ref={el}
      tabIndex={0}
      role="group"
      aria-label="Trend. Use arrow keys for exact values or select Result table."
      onPointerMove={(e) =>
        point(
          Math.max(
            0,
            Math.min(
              values.length - 1,
              Math.round(
                ((e.clientX -
                  e.currentTarget.getBoundingClientRect().left -
                  left) /
                  (right - left)) *
                  (values.length - 1),
              ),
            ),
          ),
        )
      }
      onPointerLeave={() => point(null)}
      onBlur={() => point(null)}
      onKeyDown={(e) => {
        if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
          e.preventDefault();
          point(
            Math.max(
              0,
              Math.min(
                values.length - 1,
                (cursor ?? (e.key === "ArrowRight" ? -1 : values.length)) +
                  (e.key === "ArrowRight" ? 1 : -1),
              ),
            ),
          );
        }
        if (e.key === "Escape") point(null);
      }}
    >
      <svg width="100%" height="100%" aria-hidden="true">
        <defs>
          <linearGradient id={fill} x1="0" y1="0" x2="0" y2="1">
            <stop stopColor="#62a9fa" stopOpacity=".32" />
            <stop offset="1" stopColor="#62a9fa" stopOpacity=".015" />
          </linearGradient>
        </defs>
        {ticks.map((t, i) => (
          <g key={i}>
            <path
              d={"M" + left + " " + y(t) + "H" + right}
              stroke="#e1deea"
              strokeDasharray={i ? "3 4" : undefined}
            />
            <text x={left - 12} y={y(t) + 4} textAnchor="end">
              {axis[i]}
            </text>
          </g>
        ))}
        <path
          d={line + " L" + right + " " + floor + " H" + left + " Z"}
          fill={"url(#" + fill + ")"}
        />
        <path
          d={lastPartial ? line.slice(0,line.lastIndexOf("L")) : line}
          stroke="#1755b6"
          fill="none"
          strokeWidth="2.7"
          strokeLinejoin="round"
        />
        {lastPartial && <line x1={x(values.length-2)} y1={y(values[values.length-2])}
          x2={right} y2={y(values[values.length-1])} stroke="#1755b6" strokeWidth="2.7" strokeDasharray="5 5"/>}
        {values.map((v, i) => (
          <g key={i}>
            {(values.length < 25 || i === cursor) && (
              <circle
                cx={x(i)}
                cy={y(v)}
                r={i === cursor ? 5 : 3.3}
                fill="#1755b6"
                stroke="white"
                strokeWidth="1.5"
              />
            )}
            {((!(i % stride) && i <= values.length - 1 - stride) ||
              i === values.length - 1 ||
              i === 0) && (
              <text x={x(i)} y={floor + 25} textAnchor="middle">
                {period(a.points[i].label)}{lastPartial && i===values.length-1?"*":""}
              </text>
            )}
          </g>
        ))}
        {cursor !== null && (
          <path
            d={"M" + x(cursor) + " 0V" + floor}
            stroke="#1755b6"
            strokeDasharray="3 4"
          />
        )}
      </svg>
      <div role="status">
        {active && cursor !== null && (
          <div
            className="tip"
            style={{
              left: Math.max(0, Math.min(rect.width - 165, x(cursor) - 80)),
              top:
                y(values[cursor]) < 88
                  ? y(values[cursor]) + 15
                  : y(values[cursor]) - 77,
            }}
          >
            {period(active.label)}{a.partial?.last.startsWith(active.label)?" (partial)":""}
            <strong>{num(active.value, unit)}</strong>
          </div>
        )}
      </div>
    </div>
  );
}
