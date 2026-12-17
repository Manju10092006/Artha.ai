import { useEffect, useState } from "react";
import { Link } from "wouter";
import { BACKEND_URL } from "@/lib/api";
import "./dataset-preview.css";

type Sample = { column_names: string[]; data: Record<string, unknown>[] };
type Load = { kind: "loading" | "error" | "locked" } | { kind: "ready"; sample: Sample };
const valueAt = (row: Record<string, unknown>, column: string) =>
  Object.prototype.hasOwnProperty.call(row, column) ? row[column] : null;
const missing = (value: unknown) => value == null || (typeof value === "string" && !value.trim());

export default function DatasetPreview() {
  const [load, setLoad] = useState<Load>({ kind: "loading" });
  const [retry, setRetry] = useState(0);
  const [filter, setFilter] = useState("");
  const [onlyMissing, setOnlyMissing] = useState(false);
  const [page, setPage] = useState(0);
  const pageSize = 15;
  useEffect(() => {
    const controller = new AbortController();
    const timeout = window.setTimeout(() => {
      controller.abort();
      setLoad({kind:"error"});
    }, 8000);
    setLoad({kind:"loading"});
    async function read() {
      try {
        const response = await fetch(`${BACKEND_URL}/summary`, {signal: controller.signal, cache: "no-store"});
        if (response.status === 403) {
          if (!controller.signal.aborted) setLoad({kind:"locked"});
          return;
        }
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
  const allColumns = sample?.column_names ?? [];
  const profiles = allColumns.map(column => {
    const values = sample!.data.map(row => valueAt(row, column));
    const present = values.filter(value => !missing(value));
    const kind = !present.length ? "Empty" : present.every(v => typeof v === "number" && Number.isFinite(v))
      ? "Number" : present.every(v => typeof v === "boolean") ? "Boolean"
      : present.every(v => typeof v === "string") ? "Text" : "Mixed";
    return {column, kind, missingCount: values.length - present.length};
  });
  const columns = profiles.filter(c => c.column.toLowerCase().includes(filter.trim().toLowerCase()) && (!onlyMissing || c.missingCount > 0));
  const rows = sample?.data.slice(page * pageSize, (page + 1) * pageSize) ?? [];
  const total = sample?.data.length ?? 0;
  return <main className="dataset-preview">
    <nav aria-label="Artha navigation"><Link href="/">artha<span>.</span></Link><Link href="/chat">Back to Lens <span aria-hidden="true">↗</span></Link></nav>
    <header>
      <p className="preview-kicker">Artha / Dataset workspace</p>
      <h1>Explore your data.</h1>
      <p>Inspect the active dataset, spot missing values, and review the rows before opening Lens. Counts describe the returned sample, not the full dataset.</p>
    </header>
    <section aria-label="Dataset sample" aria-busy={load.kind === "loading"}>
      {load.kind === "loading" && <p role="status">Loading dataset sample…</p>}
      {load.kind === "locked" && <div className="preview-state" role="alert"><p className="preview-kicker">Access unavailable</p><h2>Dataset access is locked</h2><p>This deployment is not serving dataset rows. No data was loaded.</p><Link href="/">Return to Artha</Link></div>}
      {load.kind === "error" && <div className="preview-state" role="alert"><p className="preview-kicker">Connection unavailable</p><h2>Dataset preview is offline</h2><p>The analytics service didn’t return a dataset sample. Check that it is running and try again.</p><button onClick={() => setRetry(v => v + 1)}>Try again</button></div>}
      {sample && (!total || !allColumns.length ? <div className="preview-state"><h2>No rows to preview</h2><p>The active dataset did not return rows or columns.</p><Link href="/upload">Open dataset upload</Link></div> : <>
        <dl className="preview-stats">
          <div><dt>Sample rows</dt><dd>{total.toLocaleString()}</dd></div>
          <div><dt>Columns</dt><dd>{profiles.length.toLocaleString()}</dd></div>
          <div><dt>Columns with gaps</dt><dd>{profiles.filter(c => c.missingCount > 0).length.toLocaleString()}</dd></div>
        </dl>
        <div className="preview-toolbar">
          <div><h2>Column profile</h2><p role="status">Showing {columns.length} of {profiles.length} columns</p></div>
          <div className="preview-controls">
            <label>Filter column names<input type="search" value={filter} onChange={e => setFilter(e.target.value)} placeholder="e.g. campaign" /></label>
            <label className="preview-checkbox"><input type="checkbox" checked={onlyMissing} onChange={e => setOnlyMissing(e.target.checked)} /> With missing values</label>
          </div>
        </div>
        {!columns.length ? <div className="preview-state"><p>No columns match these filters.</p><button onClick={() => {setFilter(""); setOnlyMissing(false);}}>Clear filters</button></div> : <>
          <ul className="preview-profiles" aria-label="Sample column profiles">{columns.map(c =>
            <li key={c.column}><strong>{c.column}</strong><span>{c.kind}</span><div><progress value={c.missingCount} max={total} aria-label={`Missing values in ${c.column}`} /><small>{c.missingCount} of {total} missing</small></div></li>
          )}</ul>
          <div className="preview-rows">
            <div><h2>Sample rows</h2><p role="status">Rows {page * pageSize + 1}–{page * pageSize + rows.length} of {total}</p></div>
            <div aria-label="Sample pagination"><button disabled={page === 0} onClick={() => setPage(p => p - 1)}>Previous</button> <button disabled={(page + 1) * pageSize >= total} onClick={() => setPage(p => p + 1)}>Next</button></div>
          </div>
          <div className="preview-table" tabIndex={0} role="region" aria-label="Scrollable dataset sample">
            <table><caption>Page {page + 1} of {Math.ceil(total / pageSize)} · values from the current API sample</caption>
              <thead><tr>{columns.map(c => <th key={c.column} scope="col">{c.column}</th>)}</tr></thead>
              <tbody>{rows.map((row, i) => <tr key={i}>{columns.map(c => { const value = valueAt(row, c.column); return <td key={c.column}>{missing(value) ? <span className="preview-missing">Missing</span> : String(value)}</td>; })}</tr>)}</tbody>
            </table>
          </div>
        </>}
      </>)}
    </section>
  </main>;
}
