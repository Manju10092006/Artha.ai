import { useEffect, useState } from "react";
import { Link } from "wouter";
import "./dataset-preview.css";

type Sample = { column_names: string[]; data: Record<string, unknown>[] };
type Load = { kind: "loading" | "error" } | { kind: "ready"; sample: Sample };
const sampleUrl = (import.meta.env.VITE_ARTHA_API_URL || "http://localhost:8000").replace(/\/$/, "");

export default function DatasetPreview() {
  const [load, setLoad] = useState<Load>({ kind: "loading" });
  const [retry, setRetry] = useState(0);
  const [filter, setFilter] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    const timeout = window.setTimeout(() => {
      controller.abort();
      setLoad({kind:"error"});
    }, 8000);
    setLoad({kind:"loading"});
    async function read() {
      try {
        const response = await fetch(`${sampleUrl}/summary`, {signal: controller.signal});
        if (!response.ok) throw new Error("Unavailable");
        const sample: Sample = await response.json();
        if (!Array.isArray(sample.column_names) || !sample.column_names.every(c => typeof c === "string")
          || !Array.isArray(sample.data) || !sample.data.every(row => row && typeof row === "object" && !Array.isArray(row))) {
          throw new Error("Invalid dataset summary");
        }
        if (!controller.signal.aborted) setLoad({kind:"ready", sample});
      } catch {
        if (!controller.signal.aborted) setLoad({kind:"error"});
      } finally {
        window.clearTimeout(timeout);
      }
    }
    void read();
    return () => { window.clearTimeout(timeout); controller.abort(); };
  }, [retry]);

  const sample = load.kind === "ready" ? load.sample : null;
  const columns = sample?.column_names.filter(c => c.toLowerCase().includes(filter.trim().toLowerCase())) ?? [];
  const rows = sample?.data.slice(0, 15) ?? [];

  return <main className="dataset-preview">
    <nav aria-label="Artha navigation"><Link href="/">Artha</Link><Link href="/chat">Back to Lens</Link></nav>
    <header>
      <p className="preview-kicker">Dataset workspace</p>
      <h1>Know your data before you query.</h1>
      <p>Inspect the active dataset’s columns and a sample of its rows. The preview doesn’t send this data to an AI provider.</p>
    </header>
    <section aria-label="Dataset sample" aria-busy={load.kind === "loading"}>
      {load.kind === "loading" && <p role="status">Loading dataset sample…</p>}
      {load.kind === "error" && <div role="alert"><h2>Sample unavailable</h2><p>The analytics service didn’t return a dataset sample. Check the service and try again.</p><button onClick={() => setRetry(v => v + 1)}>Try again</button></div>}
      {sample && (sample.data.length === 0 || sample.column_names.length === 0 ? <div><h2>No rows to preview</h2><Link href="/upload">Open dataset upload</Link></div> : <>
        <div className="preview-toolbar">
          <div><h2>Sample rows</h2><p role="status">Showing {rows.length} of {sample.data.length} returned rows · {columns.length} of {sample.column_names.length} columns</p></div>
          <label>Filter column names<input type="search" value={filter} onChange={e => setFilter(e.target.value)} placeholder="e.g. campaign" /></label>
        </div>
        {!columns.length ? <p>No columns match “{filter}”. <button onClick={() => setFilter("")}>Clear filter</button></p> :
          <div className="preview-table" tabIndex={0} role="region" aria-label="Scrollable dataset sample">
            <table><caption>First {rows.length} rows from the current API sample</caption>
              <thead><tr>{columns.map(c => <th key={c} scope="col">{c}</th>)}</tr></thead>
              <tbody>{rows.map((row, i) => <tr key={i}>{columns.map(c => <td key={c}>{row[c] == null ? <span className="preview-missing">Missing</span> : String(row[c])}</td>)}</tr>)}</tbody>
            </table>
          </div>}
      </>)}
    </section>
  </main>;
}
