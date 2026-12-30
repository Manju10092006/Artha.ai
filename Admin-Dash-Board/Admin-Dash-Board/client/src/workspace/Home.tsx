import { useState, useEffect } from "react";
import {
  ArrowUpRight,
  ArrowRight,
  Database,
  ScanLine,
  ChartSpline,
  FileText,
  Table2,
  ChartColumn,
} from "lucide-react";
import {
  Analysis,
  Source,
  Profile,
  api,
  num,
  path,
  title,
  label,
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
          <stop stopColor="#163972" />
          <stop offset=".12" stopColor="#59c8ea" />
          <stop offset=".21" stopColor="#155ebd" />
          <stop offset=".32" stopColor="#a8b3f8" />
          <stop offset=".46" stopColor="#bcdaf9" />
          <stop offset=".54" stopColor="#6774aa" />
          <stop offset=".68" stopColor="#488db7" />
          <stop offset=".79" stopColor="#90dff2" />
          <stop offset=".88" stopColor="#2956bc" />
          <stop offset="1" stopColor="#354383" />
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
          <i /> Artha AI &nbsp; / &nbsp; Analytics workspace
        </div>
        <h1>
          Ask your data.
          <br />
          Trace the <em>answer.</em>
        </h1>
        <p>
          Artha turns questions about a spreadsheet into charts and reports.
          Follow each answer back to the filters, rows and calculation behind it.
        </p>
        <div className="heroButtons">
          <button className="primary" disabled={!sample} onClick={() => enter(sample)}>
            Explore sample <ArrowRight />
          </button>
          {local ? (
            <button className="outline" onClick={() => enter(undefined, true)}>
              Import your data
            </button>
          ) : (
            <a href="#private">Local imports</a>
          )}
        </div>
        <Wave phase={i} />
      </section>
      <section id="examples" className="live">
        <div className="barhead">
          <span className="kicker">
            <ScanLine /> Live sample
          </span>
          <div role="group" aria-label="Sample dataset">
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
          <SampleReadout key={sample.id} source={sample} profile={profile.value} result={result} enter={() => enter(sample)} />
        ) : (
          <p role="status">
            {error || profile.error || sources.error || "Reading the sample…"}
          </p>
        )}
      </section>
      <section id="method">
        <h2>How Artha works</h2>
        <div className="steps">
          {[
            [
              Database,
              "Inspect the source",
              "Open a sample or import a CSV or Excel file locally. Check column types and missing values before you start.",
            ],
            [
              ScanLine,
              "Ask Artha Lens",
              "Ask for a total, average or ranking. The Evidence Ledger shows the formula and how many rows contributed.",
            ],
            [
              ChartSpline,
              "Test assumptions",
              "Change an assumption to see its effect. With enough regular history, compare a forecast against held-out dates.",
            ],
            [
              FileText,
              "Brief your team",
              "Pin charts with their original filters and download a report with the figures behind each finding.",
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
        <section className="journey" aria-labelledby="journey-title">
          <div className="journeyIntro">
            <span className="storyEyebrow">The work, in context</span>
            <h2 id="journey-title">From questions to decisions.</h2>
            <p>Follow the path from your data to an answer you can inspect.</p>
            </div>
            <article className="journeyStep"><div className="storyCopy"><span className="storyEyebrow">01 / Ask</span><h3>Questions with a trail.</h3><p>Ask for a total, average or ranking. The Evidence Ledger keeps the calculation, filters and row coverage alongside the answer.</p></div><div className="storyPanel"><span className="storyLabel">Evidence trail</span><ol><li>Choose a source</li><li>Ask a question</li><li>Inspect the calculation</li></ol><p>Based on the selected data and filters.</p></div></article>
            <article className="journeyStep"><div className="storyCopy"><span className="storyEyebrow">02 / Explore</span><h3>Change an assumption. See the effect.</h3><p>Compare a baseline with an adjusted outcome and a sensitivity range. A scenario is arithmetic, not a causal prediction.</p></div><div className="storyPanel"><span className="storyLabel">What-if simulator</span><ol><li>Baseline</li><li>Your adjustment</li><li>Scenario outcome</li></ol><p>Assumptions stay visible.</p></div></article>
            <article className="journeyStep"><div className="storyCopy"><span className="storyEyebrow">03 / Communicate</span><h3>Carry the context forward.</h3><p>Pin calculations with their original filters and download a brief of the selected data. Review unencrypted downloads before sharing.</p></div><div className="storyPanel"><span className="storyLabel">Executive brief</span><ol><li>Summary and findings</li><li>Pinned calculations</li><li>Method and scope</li></ol><p>Built from the selected dataset.</p></div></article>
        </section>
        <section className="shapeStory" id="shape" aria-labelledby="shape-title"><div className="shapeIntro"><span className="storyEyebrow">Start with the shape</span><h2 id="shape-title">Every dataset has its own language.</h2><p>Artha profiles the selected data before suggesting questions. Review the fields and missing values first: a number may be an identifier, not a measure.</p></div><ol className="roleRail"><li><b>01</b><strong>Dimensions</strong><span>Compare groups and categories</span></li><li><b>02</b><strong>Measures</strong><span>Summarize meaningful quantities</span></li><li><b>03</b><strong>Dates</strong><span>Explore a sequence over time</span></li><li><b>04</b><strong>Quality</strong><span>See gaps before drawing conclusions</span></li></ol><p className="shapeNote">Field roles are inferred from the selected dataset. Check that the interpretation fits your data.</p></section>
        <section className="signalStory" id="investigate" aria-labelledby="signal-title"><div className="signalHeading"><span className="storyEyebrow">Look closer</span><h2 id="signal-title">A signal is the beginning of a question.</h2><p>Move from a summary to the method behind it. Findings are prompts for investigation, not proof of a cause.</p></div><div className="signalColumns"><article><span>01 / Unusual values</span><h3>Find the edges.</h3><p>When there are enough observations, the anomaly screen uses an interquartile range to flag values outside its fences. Inspect the count, thresholds and caveats in the evidence.</p></article><article><span>02 / Time</span><h3>Test the horizon.</h3><p>For suitable time series, a persistence forecast includes a rolling backtest and stated assumptions. A band describes a model assumption, not a guarantee.</p></article></div></section>
        <section className="principleStory" aria-labelledby="principle-title"><span className="storyEyebrow">A more useful answer</span><h2 id="principle-title">The result matters.<br/>So does its context.</h2><div className="principleLine"><p><strong>Scope</strong><span>Which data and filters?</span></p><p><strong>Method</strong><span>What was calculated?</span></p><p><strong>Coverage</strong><span>How many rows contributed?</span></p><p><strong>Limits</strong><span>What should not be inferred?</span></p></div></section>
        <div id="private">
          <div>
            <h2>Bring your own data</h2>
            <p>
              {local
                ? "Sign in to import a CSV or single-sheet Excel workbook on this computer."
                : "This preview uses public samples. To import a CSV or single-sheet XLSX file, run the private edition on your computer."}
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
          <section className="homeFaq" aria-labelledby="faq-title"><div><span className="storyEyebrow">Good to know</span><h2 id="faq-title">Questions, answered.</h2><p>A closer look at how Artha works with your data.</p></div><div className="faqList"><details><summary>Can I bring my own data?</summary><p>In the private local edition, sign in to import a CSV or single-sheet Excel workbook. The hosted preview currently uses public samples only.</p></details><details><summary>How are answers calculated?</summary><p>Artha runs supported analytical requests against the selected dataset. Inspect the Evidence Ledger for the calculation, filters and row coverage; not every question can be answered automatically.</p></details><details><summary>Is a scenario a prediction?</summary><p>No. A scenario shows the arithmetic effect of an assumption. Forecasts need suitable time history and include a backtest and stated limitations when available.</p></details><details><summary>What can I share?</summary><p>Pin calculations and download an executive brief. Downloads are unencrypted, so review them before sharing.</p></details></div></section><footer className="homeFooter"><div className="footerTop"><div><span className="storyEyebrow">Built for curious minds</span><p>From a question to an answer you can inspect.</p></div><div><strong>The project</strong><p>Developed by three contributors.</p><a href="https://github.com/Manju10092006/Artha.ai">Explore the GitHub project ↗</a></div></div><div className="footerWordmark">Artha AI</div></footer>
          </main>
  );
}

function SampleReadout({source,profile,result:a,enter}:{
  source:Source;profile:Profile;result:Analysis;enter:()=>void;
}) {
  const [table,showTable]=useState(false);
  const {points,plan,partial}=a;
  const unit=["distinct","outliers","count"].includes(plan.op)?"":profile.columns.find(c=>c.name===plan.measure)?.unit;
  const values=points.flatMap(p=>p.value===null?[]:[p.value]);
  const min=Math.min(0,...values),max=Math.max(0,...values);
  const scale=(n:number)=>100*n/(max-min||1)+"%";
  const date=profile.columns.some(c=>c.name===plan.group&&c.role==="date");
  const heading=title(a,profile.columns);
  const group= date ? plan.grain : label(plan.group||"Result");
  const incomplete=(k:string)=>!!partial&&partial.last.startsWith(k);
  return <>
    <div className="liveBody">
      <div className="reading">
        <small>{source.synthetic?"Synthetic":"Public"} · {num(source.rows)} rows · {profile.columns.length} fields</small>
        <h2 aria-live="polite">{heading}</h2>
        <p>{a.answer}</p>
        {partial && <div className="periodNote">Partial {partial.grain} through {partial.last}</div>}
        <button onClick={enter}>Inspect calculation <ArrowUpRight /></button>
      </div>
      {table ? <div className="sampleTable" role="region" tabIndex={0} aria-label="Sample values">
        <table><thead><tr><th>{group}</th><th>{heading}</th></tr></thead>
        <tbody>{points.map(p=><tr key={p.label}><th scope="row">{p.label}{incomplete(p.label)?" (partial)":""}</th><td>{p.value===null?"No value":num(p.value,unit)}</td></tr>)}</tbody></table>
      </div> :
      <div className="slices" role="list" aria-label={heading}>
        {points.map(({label:k,value:v})=>
          <div key={k} className="slice" role="listitem" aria-label={k+(incomplete(k)?" (partial)":"")+", "+(v===null?"No value":num(v,unit))}>
            <small>{date&&plan.grain==="month"?new Date(k+"-01T00:00Z").toLocaleString("en-US",{month:"short",timeZone:"UTC"}):k}</small>
            <div className="track" style={{"--base":scale(-min)} as React.CSSProperties}>
              {v!==null&&<i className={incomplete(k)?"unfinished":v<0?"negative":""} style={{"--from":scale(Math.min(v,0)-min),"--size":scale(Math.abs(v))} as React.CSSProperties}/>}
            </div>
            <span>{v===null?"—":v.toLocaleString("en-US",{notation:"compact",maximumSignificantDigits:3})}{unit==="%"?"%":""}</span>
          </div>)}
      </div>}
    </div>
    <div className="sampleFoot">
      <code>{a.calculation}</code>
      {date&&points.length>0&&<span>{points[0].label} – {points[points.length-1].label}</span>}
      <button onClick={()=>showTable(!table)}>{table?<><ChartColumn/>Show chart</>:<><Table2/>View values</>}</button>
    </div>
  </>;
}
