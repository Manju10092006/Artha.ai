import { useRef, useState, type FormEvent } from "react";
import { Link } from "wouter";
import { uploadDataset } from "@/lib/api";
import "./landing.css";

export default function UploadPage() {
  const input = useRef<HTMLInputElement>(null);
  const submitting = useRef(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState<{rows: number; column_names: string[]} | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current) return;
    setError("");
    setSaved(null);
    const file = input.current?.files?.[0];
    if (!file || !/\.csv$/i.test(file.name)) { setError("Choose a CSV file."); return; }
    if (file.size > 5 * 1024 * 1024) { setError("CSV files must be 5 MiB or smaller."); return; }
    submitting.current = true;
    setBusy(true);
    try {
      const result = await uploadDataset(file);
      if ("error" in result) setError(result.error);
      else setSaved(result);
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  return <div className="artha-start">
    <nav aria-label="Artha navigation"><Link href="/">Artha</Link><Link href="/dataset-preview">Dataset workspace</Link></nav>
    <main className="start-hero">
      <header><p className="start-overline">Artha / Dataset upload</p><h1>Replace the active dataset.</h1>
        <p className="start-intro">Use a disposable CSV with headers and data rows in trusted local development only. Uploading replaces the current dataset. Hosted dataset access is locked.</p>
      </header>
      <section className="start-panel" aria-labelledby="upload-heading">
        <h2 id="upload-heading">Upload a CSV</h2>
        <form onSubmit={submit} aria-busy={busy}>
          <label htmlFor="dataset-csv">CSV file (up to 5 MiB)</label>
          <input className="block max-w-full my-2" id="dataset-csv" ref={input} type="file" accept=".csv,text/csv" disabled={busy} onChange={() => {setSaved(null); setError("");}} />
          <button type="submit" disabled={busy}>{busy ? "Uploading…" : "Upload dataset"}</button>
        </form>
        {error && <p role="alert" className="mt-3">{error}</p>}
        {saved && <div role="status" className="mt-4">
          <p>Saved {saved.rows.toLocaleString()} rows across {saved.column_names.length} columns.</p>
          <p>Columns: {saved.column_names.join(", ")}</p>
          <Link className="mt-2" href="/dataset-preview">Preview updated dataset</Link>
        </div>}
      </section>
    </main>
  </div>;
}
