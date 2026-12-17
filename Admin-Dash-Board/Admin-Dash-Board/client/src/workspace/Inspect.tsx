import { useState, useEffect } from "react";
import {
  ChevronLeft,
  ChevronRight,
  Search,
  Hash,
  CalendarDays,
  CaseSensitive,
  Fingerprint,
  ListFilter,
} from "lucide-react";
import {
  Profile,
  path,
  api,
  num,
  errorText,
  useRead,
  Source,
  Column,
} from "./api";
import { Dialog } from "./Dialog";
export const icons = {
  measure: Hash,
  date: CalendarDays,
  text: CaseSensitive,
  identifier: Fingerprint,
  category: ListFilter,
};
export function Status({
  error,
  retry,
}: {
  error?: string;
  retry?: () => void;
}) {
  return error ? (
    <div className="status" role="alert">
      {error}
      {retry && (
        <button className="outline" onClick={retry}>
          Try again
        </button>
      )}
    </div>
  ) : (
    <div className="status" role="status">
      <span className="spinner" />
      Reading dataset…
    </div>
  );
}
export function Preview({
  profile,
  id,
  initial,
}: {
  profile: Profile;
  id: string;
  initial: string;
}) {
  const [term, set] = useState(""),
    [query, search] = useState(""),
    [missing, filter] = useState(initial),
    [offset, page] = useState(0);
  useEffect(() => {
    const t = setTimeout(() => {
      page(0);
      search(term);
    }, 300);
    return () => clearTimeout(t);
  }, [term]);
  const url = new URLSearchParams({
    search: query,
    missing,
    offset: String(offset),
    limit: "25",
  });
  const { value, error, retry } = useRead<{ total: number; rows: string[][] }>(
    path(id) + "/preview?" + url,
  );
  return (
    <>
      <h1>Data preview</h1>
      <p>
        Search across all {num(profile.rows)} rows. Preview filters only affect
        this table.
      </p>
      <div className="row toolbar">
        <div className="search">
          <Search />
          <input
            aria-label="Search rows"
            type="search"
            placeholder="Search rows"
            value={term}
            maxLength={128}
            onChange={(e) => set(e.target.value)}
          />
        </div>
        <select
          aria-label="Filter missing values"
          value={missing}
          onChange={(e) => {
            filter(e.target.value);
            page(0);
          }}
        >
          <option value="">All rows</option>
          {profile.columns
            .filter((c) => c.missing)
            .map((c) => (
              <option key={c.name} value={c.name}>
                Missing {c.name}
              </option>
            ))}
        </select>
      </div>
      {!value ? (
        <Status error={error} retry={retry} />
      ) : (
        <>
          <div
            className="scroll grid"
            role="region"
            aria-label="Source records"
            tabIndex={0}
          >
            <table>
              <thead>
                <tr>
                  <th>#</th>
                  {profile.columns.map((c) => {
                    const Icon = icons[c.role];
                    return (
                      <th key={c.name}>
                        <Icon />
                        {c.name}
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody>
                {value.rows.map((row, i) => (
                  <tr key={i}>
                    <td>{i + offset + 1}</td>
                    {row.map((cell, j) => (
                      <td key={j}>{cell.trim() ? cell : <em>Missing</em>}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
            {!value.total && <p className="pad">No matching rows.</p>}
          </div>
          <div className="row paging">
            <small role="status">
              {value.total
                ? num(offset + 1) +
                  "–" +
                  num(offset + value.rows.length) +
                  " of " +
                  num(value.total)
                : "0 rows"}
            </small>
            <button
              className="outline"
              aria-label="Previous page"
              disabled={!offset}
              onClick={() => page(offset - 25)}
            >
              <ChevronLeft />
            </button>
            <button
              className="outline"
              aria-label="Next page"
              disabled={offset + 25 >= value.total}
              onClick={() => page(offset + 25)}
            >
              <ChevronRight />
            </button>
          </div>
        </>
      )}
    </>
  );
}
export function Schema({
  profile,
  id,
  preview,
  choose,
}: {
  profile: Profile;
  id: string;
  preview: (s: string) => void;
  choose: (s: Source) => void;
}) {
  const [term, set] = useState(""),
    [gaps, toggle] = useState(false),
    [field, edit] = useState<Column>();
  const [pending, busy] = useState(false),
    [error, fail] = useState("");
  const cols = profile.columns.filter(
    (c) =>
      (!gaps || c.missing) &&
      c.name.toLowerCase().includes(term.trim().toLowerCase()),
  );
  return (
    <>
      <h1>Schema</h1>
      <p>
        {profile.columns.length} columns · {num(profile.duplicates)} duplicate
        rows · {num(profile.columns.reduce((n, c) => n + c.missing, 0))} missing
        cells
      </p>
      <div className="row toolbar">
        <div className="search">
          <Search />
          <input
            aria-label="Find column"
            type="search"
            value={term}
            onChange={(e) => set(e.target.value)}
            placeholder="Find column"
          />
        </div>
        <label className="row">
          <input
            type="checkbox"
            checked={gaps}
            onChange={(e) => toggle(e.target.checked)}
          />
          With missing values
        </label>
      </div>
      <div
        className="scroll"
        role="region"
        aria-label="Column profiles"
        tabIndex={0}
      >
        <table>
          <thead>
            <tr>
              {[
                "Column",
                "Role",
                "Distinct",
                "Missing",
                "Range or examples",
              ].map((h) => (
                <th key={h}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {cols.map((c) => {
              const Icon = icons[c.role];
              return (
                <tr key={c.name}>
                  <td>
                    <button
                      className="link"
                      onClick={() => {
                        fail("");
                        edit(c);
                      }}
                    >
                      {c.name}
                    </button>
                  </td>
                  <td>
                    <Icon />
                    {c.role}
                  </td>
                  <td>{num(c.distinct)}</td>
                  <td>
                    {c.missing ? (
                      <button
                        className="link"
                        aria-label={
                          "View " + num(c.missing) + " missing " + c.name
                        }
                        onClick={() => preview(c.name)}
                      >
                        {num(c.missing)}
                      </button>
                    ) : (
                      0
                    )}
                  </td>
                  <td>
                    {c.role === "measure"
                      ? num(c.min, c.unit) + " – " + num(c.max, c.unit)
                      : c.examples.join(", ") || "—"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {!cols.length && <p className="pad">No columns match these filters.</p>}
      </div>
      {field && (
        <Dialog
          locked={pending}
          heading={field.name}
          close={() => edit(undefined)}
        >
          <p>
            {field.role} · {field.distinct} distinct · {field.missing} missing
          </p>
          <p>Examples · {field.examples.join(", ") || "No nonblank values"}</p>
          {field.mean != null && (
            <p>Arithmetic mean · {num(field.mean, field.unit)}</p>
          )}
          {/^[a-f0-9]{32}$/.test(id) && (
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                busy(true);
                fail("");
                const role = new FormData(e.currentTarget).get("role");
                const roles = Object.fromEntries(
                  profile.columns.map((c) => [
                    c.name,
                    c === field ? role : c.role,
                  ]),
                );
                try {
                  choose(await api<Source>(path(id) + "/revise", { roles }));
                } catch (e) {
                  fail(errorText(e));
                } finally {
                  busy(false);
                }
              }}
            >
              <label>
                Change role in a new copy
                <select name="role" defaultValue={field.role}>
                  {Object.keys(icons).map((r) => (
                    <option key={r}>{r}</option>
                  ))}
                </select>
              </label>
              <button className="primary" disabled={pending}>
                Create revised dataset
              </button>
            </form>
          )}
          {error && <p role="alert">{error}</p>}
        </Dialog>
      )}
    </>
  );
}
