import { useState, useEffect } from "react";
import {
  ArrowUpRight,
  ArrowRight,
  Database,
  ScanLine,
  ChartSpline,
  FileText,
} from "lucide-react";
import {
  Analysis,
  Source,
  Profile,
  api,
  num,
  path,
  title,
  useRead,
} from "./api";

function Wave({ phase }: { phase: number }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 1440 364"
      preserveAspectRatio="none"
      className="wave"
    >
      <defs>
        <linearGradient id="spectrum">
          <stop stopColor="#4c465b" />
          <stop offset=".12" stopColor="#b0a2fb" />
          <stop offset=".21" stopColor="#756997" />
          <stop offset=".32" stopColor="#e7a4dd" />
          <stop offset=".46" stopColor="#b6c7ed" />
          <stop offset=".54" stopColor="#624b96" />
          <stop offset=".68" stopColor="#849bb2" />
          <stop offset=".79" stopColor="#efbce5" />
          <stop offset=".88" stopColor="#7664ae" />
          <stop offset="1" stopColor="#837990" />
        </linearGradient>
      </defs>
      {Array.from({ length: 94 }, (_, i) => {
        const t = i / 93,
          s = Math.sin(t * 4.4 + phase);
        return (
          <path
            key={i}
            fill="none"
            stroke="url(#spectrum)"
            strokeOpacity={0.31 + 0.38 * Math.sin(t * 9) ** 2}
            strokeWidth={0.65 + t * 0.85}
            d={`M-30 ${75 + 190 * t} C 165 ${-120 + 270 * t + 90 * s} 290 ${345 - 290 * t} 505 ${220 - 55 * t} S 820 ${100 + 190 * t} 1020 ${185 + 50 * s} S 1270 ${-95 + 290 * t} 1470 ${260 - 120 * t + 50 * s}`}
          />
        );
      })}
    </svg>
  );
}
export function Home({
  enter,
  local,
}: {
  enter: (s?: Source, upload?: boolean) => void;
  local: boolean;
}) {
  const sources = useRead<Source[]>("/datasets");
  const examples =
    sources.value?.filter((s) => s.synthetic || s.id === "sample") || [];
  const [i, pick] = useState(0),
    sample = examples[i];
  const profile = useRead<Profile>(sample ? path(sample.id) : "");
  const [result, set] = useState<Analysis>(),
    [error, fail] = useState("");
  useEffect(() => {
    const c = new AbortController();
    set(undefined);
    fail("");
    if (sample && profile.value)
      api<Analysis>(
        path(sample.id) + "/analyze",
        { plan: profile.value.defaultPlan },
        c.signal,
      )
        .then((a) => {
          if (!c.signal.aborted) set(a);
        })
        .catch(() => {
          if (!c.signal.aborted) fail("Unable to calculate the example.");
        });
    return () => c.abort();
  }, [sample, profile.value]);
  const max = Math.max(
    1,
    ...(result?.points.map((p) => Math.abs(p.value || 0)) || []),
  );
  return (
    <main className="home">
      <header>
        <div className="brand">
          <img src="/mark.svg" alt="" />
          Artha<span>AI</span>
        </div>
        <a href="#examples">Live analysis</a>
        <a href="#method">How it works</a>
        <button className="primary" onClick={() => enter()}>
          Open workspace <ArrowUpRight />
        </button>
      </header>
      <section className="intro">
        <div className="kicker">
          <i /> ARTHA LENS &nbsp; / &nbsp; DATA INTELLIGENCE
        </div>
        <h1>
          Ask a question.
          <br />
          See the <em>evidence.</em>
        </h1>
        <p>
          Explore a dataset in conversation, test an assumption and take the
          numbers behind your answer into a report.
        </p>
        <div className="heroButtons">
          <button className="primary" onClick={() => enter(sample)}>
            Explore sample <ArrowRight />
          </button>
          {local ? (
            <button className="outline" onClick={() => enter(undefined, true)}>
              Import your data
            </button>
          ) : (
            <a href="#private">Use your own data</a>
          )}
        </div>
        <Wave phase={i} />
      </section>
      <section id="examples" className="live">
        <div className="barhead">
          <span className="kicker">
            <ScanLine /> LIVE CALCULATION
          </span>
          <div>
            {examples.map((s, j) => (
              <button
                aria-pressed={i === j}
                key={s.id}
                onClick={() => {
                  if (j !== i) {
                    pick(j);
                    set(undefined);
                  }
                }}
              >
                {s.name}
              </button>
            ))}
          </div>
        </div>
        {sample && profile.value && result ? (
          <div className="liveBody">
            <div>
              <small>
                {num(sample.rows)} rows &nbsp; / &nbsp;{" "}
                {profile.value.columns.length} fields
              </small>
              <h2>{title(result, profile.value.columns)}</h2>
              <code>{result.calculation}</code>
              <p>{result.answer}</p>
              {result.partial && (
                <small>Partial period through {result.partial.last}</small>
              )}
              <button onClick={() => enter(sample)}>
                Inspect calculation <ArrowUpRight />
              </button>
            </div>
            <div className="slices">
              {result.points.map((v, j) => (
                <div
                  key={j}
                  className="slice"
                  tabIndex={0}
                  aria-label={v.label + " " + num(v.value)}
                >
                  <span>{num(v.value)}</span>
                  <i
                    style={{
                      height: (Math.abs(v.value || 0) * 74) / max + "%",
                    }}
                  />
                  <small>{v.label}</small>
                </div>
              ))}
            </div>
          </div>
        ) : (
          <p role="status">
            {error || profile.error || sources.error || "Reading the sample…"}
          </p>
        )}
      </section>
      <section id="method">
        <h2>From first look to final brief</h2>
        <div className="steps">
          {[
            [
              Database,
              "Inspect the source",
              "Preview rows, check missing values and correct the roles of columns.",
            ],
            [
              ScanLine,
              "Ask Artha Lens",
              "Ask for a full analysis or follow a calculation into the Evidence Ledger.",
            ],
            [
              ChartSpline,
              "Test assumptions",
              "Compare a scenario with a baseline or backtest a forecast on dated records.",
            ],
            [
              FileText,
              "Brief your team",
              "Download a summary with highlights, concerns and calculations.",
            ],
          ].map(([Icon, name, copy], idx) => {
            const Mark = Icon as typeof Database;
            return (
              <div key={idx}>
                <Mark />
                <h3>{String(name)}</h3>
                <p>{String(copy)}</p>
              </div>
            );
          })}
        </div>
        <div id="private">
          <div>
            <h2>Bring your own data</h2>
            <p>
              {local
                ? "Sign in to import a CSV or single-sheet Excel workbook on this computer."
                : "Private imports are available in the local edition. This site uses public examples only."}
            </p>
          </div>
          {local ? (
            <button className="primary" onClick={() => enter(undefined, true)}>
              Start import
            </button>
          ) : (
            <a href="https://github.com/Manju10092006/Artha.ai/blob/main/docs/local.md">
              Local setup guide ↗
            </a>
          )}
        </div>
      </section>
    </main>
  );
}
