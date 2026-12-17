import { useEffect, useRef, useState } from "react";
import { ArrowDownRight, ArrowRight, Database, Search, SlidersHorizontal } from "lucide-react";
import { Link } from "wouter";
import { BACKEND_URL } from "@/lib/api";
import "./landing.css";

type State = "initial" | "checking" | "locked" | "offline" | "empty" | "ready";
const message: Record<State, {title: string; detail: string}> = {
  initial: {title:"Dataset not checked", detail:"Check connection and availability before you begin."},
  checking: {title:"Checking the dataset", detail:"Waiting for a response from the analytics API."},
  locked: {title:"Dataset access is locked", detail:"This hosted API is not serving dataset rows. Upload and analysis are not available here."},
  offline: {title:"Dataset status unavailable", detail:"The API was unreachable or did not return a usable dataset summary. Check the service and try again."},
  empty: {title:"No rows to explore", detail:"The API responded, but its current sample has no rows or columns."},
  ready: {title:"Dataset sample available", detail:"Start with the preview to see which columns you can ask Lens about."},
};

export default function LandingPage() {
  const [state, setState] = useState<State>("initial");
  const requestRef = useRef<AbortController | null>(null);
  useEffect(() => () => requestRef.current?.abort(), []);

  async function checkDataset() {
    requestRef.current?.abort();
    const controller = new AbortController();
    requestRef.current = controller;
    let timedOut = false;
    const timeout = window.setTimeout(() => { timedOut = true; controller.abort(); }, 8000);
    setState("checking");
    try {
      const response = await fetch(`${BACKEND_URL}/summary`, { signal: controller.signal });
      if (controller.signal.aborted) return;
      if (response.status === 403) { setState("locked"); return; }
      if (!response.ok) throw new Error("Summary unavailable");
      const body = await response.json();
      if (!Array.isArray(body?.column_names) || !Array.isArray(body?.data)) throw new Error("Invalid summary");
      if (!controller.signal.aborted) setState(body.column_names.length && body.data.length ? "ready" : "empty");
    } catch {
      if (!controller.signal.aborted || timedOut) setState("offline");
    } finally {
      window.clearTimeout(timeout);
    }
  }

  return <div className="artha-start">
    <nav aria-label="Artha navigation"><Link href="/" className="artha-mark">artha<span>.</span></Link><Link href="/dataset-preview">Dataset workspace <ArrowRight size={16} aria-hidden="true" /></Link></nav>
    <main>
      <div className="start-hero">
        <header>
          <p className="start-overline">Artha / Analytics workspace</p>
          <h1>Understand the data behind your questions.</h1>
          <p className="start-intro">Start with the columns and rows you have, then use Lens to ask about a metric you can verify.</p>
          <Link href="/dataset-preview" className="start-action">Open dataset workspace <ArrowDownRight size={19} aria-hidden="true" /></Link>
        </header>
        <section className="start-panel" aria-labelledby="start-access">
          <p className="start-overline" id="start-access"><Database size={17} aria-hidden="true" /> Dataset access</p>
          <div role="status" aria-live="polite">
            <h2>{message[state].title}</h2>
            <p>{message[state].detail}</p>
          </div>
          <div className="start-controls">
            <button type="button" onClick={checkDataset} disabled={state === "checking"}>{state === "initial" ? "Check dataset access" : state === "checking" ? "Checking…" : "Check again"}</button>
            {state === "ready" && <Link href="/chat">Open Lens <ArrowRight size={15} aria-hidden="true" /></Link>}
            {state === "empty" && <Link href="/upload">Open upload <ArrowRight size={15} aria-hidden="true" /></Link>}
          </div>
        </section>
      </div>
      <section className="start-steps" aria-labelledby="start-steps-title">
        <h2 id="start-steps-title">From rows to a useful question</h2>
        <ol>
          <li><Search aria-hidden="true" /><h3>Inspect the sample</h3><p>Review what each column contains. Sample rows do not describe the whole dataset.</p></li>
          <li><SlidersHorizontal aria-hidden="true" /><h3>Choose a metric and a group</h3><p>Pick columns that actually exist, such as revenue and campaign, if they are present.</p></li>
          <li><ArrowDownRight aria-hidden="true" /><h3>Ask, then check</h3><p>Ask a specific question in Lens and compare the answer against the available data.</p></li>
        </ol>
      </section>
    </main>
    <footer>Artha Analytics <span>Dataset access depends on the connected service.</span></footer>
  </div>;
}
