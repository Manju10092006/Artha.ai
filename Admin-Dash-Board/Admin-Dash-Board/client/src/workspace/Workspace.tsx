import { useState, useEffect, useRef, useCallback } from "react";
import { PanelGroup, Panel, PanelResizeHandle } from "react-resizable-panels";
import {
  Bookmark,
  Database,
  ChartNoAxesCombined,
  Table2,
  Network,
  FileText,
  Download,
  SlidersHorizontal,
  MessageSquareText,
  FilePlus2,
  ArrowRight,
  Check,
  ChevronDown,
  ListOrdered,
  Printer,
  ArrowUp,
  ArrowDown,
  X,
  FolderOpen,
  ScanLine,
  BookOpen,
} from "lucide-react";
import {
  Source,
  Session,
  Saved,
  Analysis,
  Profile,
  api,
  path,
  num,
  title,
  download,
  errorText,
} from "./api";
import { Status, Preview, Schema } from "./Inspect";
import { Builder } from "./Builder";
import { Chart } from "./Chart";
import { Assistant, Turn } from "./Assistant";
import { Dialog } from "./Dialog";
import { Overview, Lab, Intent, useBrief } from "./Studio";
import { LayoutDashboard, FlaskConical, TrendingUp } from "lucide-react";
import { Plan, useRead } from "./api";
import { Bookmarks } from "./Saved";
type Props = {
  profile: Profile;
  source: Source;
  session: Session;
  assistant: boolean;
  toggle: (b: boolean) => void;
  signIn: () => void;
  choose: (s: Source) => void;
  command: boolean;
  open: (b: boolean) => void;
  library: () => void;
};
type Entry = { id: number; q: string; a: Analysis };
const tabs = {
  Ledger: ChartNoAxesCombined,
  Board: LayoutDashboard,
  Simulate: FlaskConical,
  Forecast: TrendingUp,
  Data: Table2,
  Schema: Network,
  Report: FileText,
};
type Tab = keyof typeof tabs;
const routes: Record<Tab, string> = {
  Ledger: "/chat",
  Board: "/dashboard",
  Data: "/dataset-preview",
  Schema: "/schema",
  Report: "/report",
  Forecast: "/forecast",
  Simulate: "/simulate",
};
function currentTab(): Tab {
  if (location.pathname === "/dashboard/analytics") return "Board";
  return (
    (Object.keys(routes) as Tab[]).find(
      (t) => routes[t] === location.pathname,
    ) || "Ledger"
  );
}
const unitFor = (a: Analysis, p: Profile) =>
  ["distinct", "count", "outliers"].includes(a.plan.op)
    ? ""
    : p.columns.find((c) => c.name === a.plan.measure)?.unit || "";
export function Workspace({
  source,
  session,
  profile,
  assistant,
  toggle,
  signIn,
  choose,
  command,
  open,
  library,
}: Props) {
  const [tab, view] = useState<Tab>(currentTab);
  const [dialog, show] = useState<
    "save" | "saved" | "dialogue" | "builder" | "export" | "history" | ""
  >("");
  const [missing, blank] = useState(""),
    [turns, log] = useState<Turn[]>([]),
    [ledger, record] = useState<Entry[]>([]);
  const [temporary, setTemporary] = useState<Saved[]>([]);
  const sequence = useRef(0);
  const [index, select] = useState(0),
    [report, curate] = useState<Entry[]>([]);
  const [busy, wait] = useState(false),
    [error, fail] = useState(""),
    [search, find] = useState("");
  const [compact, narrow] = useState(matchMedia("(max-width:999px)").matches);
  const pane = useRef<HTMLDialogElement>(null),
    main = useRef<HTMLElement>(null),
    request = useRef<AbortController>();
  const entry = ledger[index],
    a = entry?.a;
  const [intent, tool] = useState<Intent>({ action: "board" }),
    [focus, change] = useState("");
  const filters = a?.plan.filters || [];
  const overview = useBrief(source.id, filters, focus || undefined);
  const stored = !!session.user && source.id !== "sample";
  const history = useRead<{ q: string; message: string; plan?: Plan }[]>(
    stored && dialog === "dialogue" ? path(source.id) + "/history" : "",
  );
  const [proposal, offer] = useState<Plan>();
  const close = () => {
    show("");
    offer(undefined);
  };
  useEffect(() => {
    function navigate() {
      blank("");
      view(currentTab());
      close();
      if (compact) toggle(false);
      main.current?.scrollTo(0, 0);
    }
    window.addEventListener("popstate", navigate);
    return () => window.removeEventListener("popstate", navigate);
  }, [compact, toggle]);
  function route(t: Tab) {
    if (location.pathname !== routes[t])
      window.history.pushState({}, "", routes[t]);
    view(t);
  }
  const go = (t: Tab) => {
    blank("");
    route(t);
    close();
    main.current?.scrollTo(0, 0);
  };
  const reveal = (i: number) => {
    go("Ledger");
    select(i);
    if (compact) toggle(false);
  };
  function add(result: Analysis, q = "") {
    const item = {
      id: ++sequence.current,
      a: result,
      q: q || title(result, profile.columns),
    };
    record((prev) => [item, ...prev.slice(0, 49)]);
    reveal(0);
  }
  const reset = useCallback(() => {
    const controller = new AbortController();
    request.current?.abort();
    request.current = controller;
    fail("");
    wait(true);
    api<Analysis>(
      path(source.id) + "/analyze",
      { plan: profile.defaultPlan },
      controller.signal,
    )
      .then((result) => {
        if (!controller.signal.aborted) {
          record([
            {
              id: ++sequence.current,
              q: title(result, profile.columns),
              a: result,
            },
          ]);
          select(0);
        }
      })
      .catch((e) => {
        if (!controller.signal.aborted) fail(errorText(e));
      })
      .finally(() => {
        if (!controller.signal.aborted) wait(false);
      });
  }, [source, profile]);
  useEffect(() => {
    reset();
    return () => request.current?.abort();
  }, [reset]);
  useEffect(() => {
    const m = matchMedia("(max-width:999px)");
    function change() {
      narrow(m.matches);
      toggle(!m.matches);
    }
    m.addEventListener("change", change);
    return () => m.removeEventListener("change", change);
  }, [toggle]);
  useEffect(() => {
    if (compact && assistant) pane.current?.showModal();
    else pane.current?.close();
  }, [assistant, compact]);
  async function ask(q: string, model = false) {
    if (busy) return;
    wait(true);
    log((t) => [...t.slice(-29), { q }]);
    const c = new AbortController();
    request.current = c;
    try {
      const response = await api<
        {
          results?: Analysis[];
          message?: string;
          choices?: string[];
          proposal?: Plan;
          canModel?: boolean;
        } & Partial<Intent>
      >(
        path(source.id) + "/lens",
        { question: q, previous: a?.plan, model },
        c.signal,
      );
      if (c.signal.aborted) return;
      const {
        results,
        message,
        choices,
        action,
        measure,
        percent,
        proposal,
        canModel,
      } = response;
      log((t) => [
        ...t.slice(0, -1),
        {
          q,
          a: results?.at(-1),
          steps: results,
          message,
          choices,
          proposal,
          canModel,
        },
      ]);
      if (results)
        results.forEach((r, i) =>
          add(r, results.length > 1 ? "Step " + (i + 1) + " · " + q : q),
        );
      if (action) {
        tool({ action, measure, percent });
        go(
          (
            {
              scenario: "Simulate",
              forecast: "Forecast",
              board: "Board",
              report: "Report",
            } as const
          )[action],
        );
        if (compact) toggle(false);
      }
      fail("");
    } catch (e) {
      if (!c.signal.aborted)
        log((t) => [...t.slice(0, -1), { q, error: errorText(e) }]);
    } finally {
      if (!c.signal.aborted) wait(false);
    }
  }
  const bookmarks = () =>
    session.user || !session.enabled ? show("saved") : signIn();
  const actions: [string, () => void][] = [
    ["Switch dataset", library],
    ...Object.keys(tabs).map((t): [string, () => void] => [
      t,
      () => go(t as Tab),
    ]),
    ["Ask Artha", () => toggle(true)],
    ["Saved analyses", bookmarks],
    ["Edit analysis", () => show("builder")],
    ...profile.suggestions.map((q): [string, () => void] => [
      q,
      () => {
        toggle(true);
        ask(q);
      },
    ]),
  ];
  const copilot = (
    <Assistant
      {...{ source, profile, turns, busy, ask }}
      history={() => {
        if (compact) toggle(false);
        show("dialogue");
      }}
      review={(plan) => {
        if (compact) toggle(false);
        offer(plan);
        show("builder");
      }}
      revisit={(res) => {
        const i = ledger.findIndex((e) => e.a === res);
        i < 0 ? add(res) : reveal(i);
      }}
      reset={() => {
        log([]);
        reset();
        go("Ledger");
      }}
      collapse={() => toggle(false)}
    />
  );
  const pinned = report.includes(entry);
  const content = (
    <section className="canvas" aria-label="Analysis" ref={main} tabIndex={-1}>
      {tab === "Board" || tab === "Report" ? (
        <>
          {tab === "Board" && (
            <button className="outline" onClick={() => show("builder")}>
              <SlidersHorizontal />
              Edit dashboard filters
            </button>
          )}
          <Overview
            report={tab === "Report"}
            source={source}
            profile={profile}
            state={overview}
            extra={report.map((e) => e.a)}
            focus={focus}
            change={change}
            filters={filters}
            reset={() => {
              reset();
            }}
            open={(a) => add(a)}
          />
          {tab === "Board" ? null : (
            <Report
              {...{ source, profile, report, curate }}
              back={() => go("Ledger")}
            />
          )}
        </>
      ) : tab === "Simulate" || tab === "Forecast" ? (
        <Lab
          key={tab + JSON.stringify(intent)}
          id={source.id}
          profile={profile}
          intent={{
            ...(intent.action === (tab === "Forecast" ? "forecast" : "scenario")
              ? intent
              : {}),
            action: tab === "Forecast" ? "forecast" : "scenario",
          }}
          filters={filters}
        />
      ) : tab === "Data" ? (
        <Preview profile={profile} id={source.id} initial={missing} />
      ) : tab === "Schema" ? (
        <Schema
          profile={profile}
          id={source.id}
          choose={choose}
          preview={(column) => {
            blank(column);
            route("Data");
          }}
        />
      ) : (
        <>
          <div className="row topActions">
            <button className="eyebrow" onClick={() => show("history")}>
              <ListOrdered />
              Evidence ledger{" "}
              <span>{String(ledger.length - index).padStart(2, "0")}</span>
              <ChevronDown />
            </button>
            <div className="spacer" />
            <button
              title="Save analysis"
              aria-label="Save analysis"
              disabled={!a || busy}
              onClick={() =>
                session.user || !session.enabled ? show("save") : signIn()
              }
            >
              <Bookmark />
              <span>Save</span>
            </button>
            <button
              disabled={!a || busy}
              aria-label="Export"
              onClick={() => show("export")}
            >
              <Download />
              <span>Export</span>
            </button>
            <button
              className="outline"
              disabled={!a || busy || (!pinned && report.length >= 12)}
              onClick={() =>
                pinned ? go("Report") : curate([...report, entry])
              }
            >
              {pinned ? <Check /> : <FilePlus2 />}
              {pinned ? "In report" : "Add to report"}
            </button>
          </div>
          {!a && !error ? (
            <Status />
          ) : !a ? (
            <>
              <Status error={error} retry={reset} />
              <button className="outline" onClick={() => show("builder")}>
                Build analysis
              </button>
            </>
          ) : (
            <article key={entry.id}>
              <h1>{title(a, profile.columns)}</h1>
              {entry.q !== title(a, profile.columns) && (
                <p className="original">{entry.q}</p>
              )}
              <div className="row metadata">
                <Database />
                {num(profile.rows)} rows <i /> {profile.columns.length} columns{" "}
                <i />
                {num(a.used)} used
              </div>
              <div className="row formula">
                <button
                  className="edit"
                  disabled={busy}
                  onClick={() => show("builder")}
                >
                  <SlidersHorizontal />
                  Edit analysis
                </button>
                <code>{a.calculation}</code>
              </div>
              {a.partial && (
                <div className="coverage">
                  Partial {a.partial.grain} · Data through {a.partial.last}
                </div>
              )}
              <div className="trust">
                Validated calculation · {num(a.used)} of {num(a.matched)}{" "}
                matching rows used · {num(profile.duplicates)} repeated rows
                across the dataset
              </div>
              <Chart a={a} unit={unitFor(a, profile)} />
              <Evidence {...{ a, source }} />
              {overview.value && (
                <button className="outline" onClick={() => go("Board")}>
                  Dashboard · {overview.value.findings.length} findings
                </button>
              )}
            </article>
          )}
        </>
      )}
    </section>
  );
  return (
    <main className="body" aria-label="Dataset workspace">
      <nav aria-label="Workspace">
        {Object.entries(tabs).map(([t, Icon]) => (
          <button
            key={t}
            aria-current={tab === t ? "page" : undefined}
            onClick={() => go(t as Tab)}
          >
            <Icon />
            {t}
            {t === "Report" && !!report.length && <b>{report.length}</b>}
          </button>
        ))}
        <button onClick={bookmarks}>
          <FolderOpen />
          Saved
        </button>
        <div className="spacer" />
        <button
          className="askToggle"
          onClick={() => toggle(!assistant)}
          aria-pressed={assistant}
        >
          <MessageSquareText />
          Ask
        </button>
      </nav>
      <PanelGroup direction="horizontal" autoSaveId={undefined}>
        <Panel id="analysis" order={1} minSize={54}>
          {content}
        </Panel>
        {!compact && assistant && (
          <>
            <PanelResizeHandle
              aria-label="Resize assistant"
              className="handle"
            />
            <Panel
              order={2}
              id="assistant"
              defaultSize={29}
              minSize={24}
              maxSize={44}
            >
              {copilot}
            </Panel>
          </>
        )}
      </PanelGroup>
      {compact && (
        <dialog
          className="mobile"
          ref={pane}
          aria-label="Ask Artha"
          onCancel={() => toggle(false)}
        >
          {assistant && copilot}
        </dialog>
      )}
      {dialog === "builder" && (
        <Builder
          {...{ profile, close }}
          id={source.id}
          initial={proposal || a?.plan || profile.defaultPlan}
          done={(result) => {
            add(result);
            if (tab === "Board") {
              window.history.replaceState({}, "", "/dashboard");
              view("Board");
            }
          }}
        />
      )}
      {(dialog === "save" || dialog === "saved") && (
        <Bookmarks
          {...{ source, close }}
          temporary={
            session.enabled
              ? undefined
              : { items: temporary, update: setTemporary }
          }
          save={dialog === "save" ? a : undefined}
          done={(result) => add(result)}
        />
      )}
      {dialog === "dialogue" && (
        <Dialog heading="Conversation history" close={close}>
          <p>
            {stored
              ? "Last 20 questions encrypted with this private dataset."
              : "Recent questions in this tab."}
          </p>
          {(stored
            ? history.value
            : turns
                .slice()
                .reverse()
                .map((t) => ({
                  q: t.q,
                  message: t.message || t.a?.answer || t.error,
                  plan: t.a?.plan,
                }))
          )?.map((item, i) => (
            <div key={i} className="historyItem">
              <strong>{item.q}</strong>
              <p>{item.message}</p>
              {item.plan && (
                <button
                  onClick={() => {
                    offer(item.plan);
                    show("builder");
                  }}
                >
                  Review calculation
                </button>
              )}
            </div>
          ))}
          {history.error && <p role="alert">{history.error}</p>}
          {stored && !!history.value?.length && (
            <button
              className="outline"
              onClick={async () => {
                try {
                  await api(
                    path(source.id) + "/history",
                    undefined,
                    undefined,
                    "DELETE",
                  );
                  log([]);
                  close();
                } catch {
                  history.retry();
                }
              }}
            >
              Clear saved conversation
            </button>
          )}
        </Dialog>
      )}
      {dialog === "history" && (
        <Dialog heading="Evidence ledger" close={close}>
          <p>
            Recent calculations for {source.name} in this tab. Save a
            calculation to keep it.
          </p>
          <div className="list">
            {ledger.map(({ q, a }, i) => (
              <button
                disabled={busy}
                className="entry"
                key={i}
                onClick={() => reveal(i)}
              >
                <code>{String(ledger.length - i).padStart(2, "0")}</code>
                <span>
                  {q}
                  <small>{a.calculation}</small>
                </span>
                {i === index && <Check />}
              </button>
            ))}
          </div>
        </Dialog>
      )}
      {dialog === "export" && a && (
        <Dialog heading="Export analysis" close={close}>
          <p>
            Exports include the displayed groups. Downloaded files are
            unencrypted.
          </p>
          <div className="stack">
            {(["csv", "json"] as const).map((f) => (
              <button
                className="outline"
                key={f}
                onClick={() => {
                  download(a, source, unitFor(a, profile), f);
                  close();
                }}
              >
                <Download />
                {f === "csv" ? "Results · CSV" : "Results and method · JSON"}
              </button>
            ))}
          </div>
        </Dialog>
      )}
      {command && (
        <Dialog
          heading="Commands"
          close={() => {
            open(false);
            find("");
          }}
        >
          <input
            autoFocus
            type="search"
            placeholder="Search this workspace"
            aria-label="Search commands"
            value={search}
            onChange={(e) => find(e.target.value)}
          />
          <div className="list">
            {actions
              .filter(([n]) => n.toLowerCase().includes(search.toLowerCase()))
              .map(([n, f]) => (
                <button
                  key={n}
                  disabled={busy}
                  className="entry"
                  onClick={() => {
                    open(false);
                    find("");
                    f();
                  }}
                >
                  <ArrowRight />
                  {n}
                </button>
              ))}
          </div>
        </Dialog>
      )}
    </main>
  );
}
function Evidence({ source, a }: { a: Analysis; source: Source }) {
  return (
    <section className="evidence">
      <h2>
        <ScanLine />
        Insight
      </h2>
      <p>{a.answer}</p>
      {a.notes
        .filter((_, i) => !a.partial || i > 0)
        .map((n) => (
          <small key={n}>{n}</small>
        ))}
      <details>
        <summary>Calculation &amp; source</summary>
        <p>
          {source.name} ·{" "}
          {source.id === "sample"
            ? "Public sample · 55,555 CSV records, malformed trailer excluded"
            : source.synthetic
              ? "Synthetic example"
              : source.id.slice(0, 8)}
        </p>
        <code>{a.calculation}</code>
        <p>
          {num(a.matched)} rows match the filters. {num(a.used)} contribute
          values before limiting groups.
        </p>
        {a.plan.group && (
          <p>
            Grouped by {a.plan.group}.{" "}
            {a.plan.sort === "natural"
              ? "Group order"
              : a.plan.sort === "desc"
                ? "Highest first"
                : "Lowest first"}
            , up to {a.plan.limit} groups.
          </p>
        )}
      </details>
    </section>
  );
}
function Report({
  source,
  profile,
  report,
  curate,
  back,
}: {
  source: Source;
  profile: Profile;
  report: Entry[];
  curate: (v: Entry[]) => void;
  back: () => void;
}) {
  function move(i: number, j: number) {
    const copy = [...report];
    copy.splice(j, 0, ...copy.splice(i, 1));
    curate(copy);
  }
  return (
    <div className="report">
      <div className="row">
        <h1>{source.name}</h1>
        <div className="spacer" />
        {!!report.length && (
          <button className="primary" onClick={() => window.print()}>
            <Printer />
            Print report
          </button>
        )}
      </div>
      <p>
        Analysis report · {num(source.rows)} rows · {profile.columns.length}{" "}
        columns
      </p>
      <p className="hint">
        Arrange up to 12 analyses, then print or save as PDF. This draft clears
        on refresh or dataset change.
      </p>
      {!report.length ? (
        <button className="outline" onClick={back}>
          <BookOpen />
          Select an analysis from the ledger
        </button>
      ) : (
        report.map(({ id, a, q }, i) => (
          <article key={id}>
            <div className="row">
              <h2>
                {i + 1}. {q}
              </h2>
              <div className="spacer" />
              <button
                aria-label="Move up"
                disabled={!i}
                onClick={() => move(i, i - 1)}
              >
                <ArrowUp />
              </button>
              <button
                aria-label="Move down"
                disabled={i === report.length - 1}
                onClick={() => move(i, i + 1)}
              >
                <ArrowDown />
              </button>
              <button
                aria-label="Remove from report"
                onClick={() => curate(report.filter((_, k) => k !== i))}
              >
                <X />
              </button>
            </div>
            <p>{a.calculation}</p>
            {a.partial && <p>{a.notes[0]}</p>}
            <Chart a={a} unit={unitFor(a, profile)} />
            <Evidence {...{ a, source }} />
            <table>
              <thead>
                <tr>
                  <th>{a.plan.group || "Result"}</th>
                  <th>{title(a, profile.columns)}</th>
                </tr>
              </thead>
              <tbody>
                {a.points.map((v, j) => (
                  <tr key={j}>
                    <td>{v.label}</td>
                    <td>{num(v.value, unitFor(a, profile))}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </article>
        ))
      )}{" "}
    </div>
  );
}
