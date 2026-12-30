import { useEffect, useLayoutEffect, useRef, useState, ReactNode, FormEvent } from "react";
import {
  X,
  LockKeyhole,
  UploadCloud,
  Trash2,
  Database,
  Check,
} from "lucide-react";
import { Session, api, Source, path, num, errorText } from "./api";
export function Dialog({
  heading,
  close,
  children,
  locked = false,
}: {
  heading: string;
  close: () => void;
  children: ReactNode;
  locked?: boolean;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = dialog.current!;
    d.showModal();
    return () => d.close();
  }, []);
  return (
    <dialog
      ref={dialog}
      aria-labelledby="heading"
      onCancel={(e) => {
        e.preventDefault();
        if (!locked) close();
      }}
    >
      <header>
        <h2 id="heading">{heading}</h2>
        <button aria-label="Close" disabled={locked} onClick={close}>
          <X />
        </button>
      </header>
      {children}
    </dialog>
  );
}
export function Account({
  session,
  close,
  done,
}: {
  session: Session;
  close: () => void;
  done: (session: Session) => void;
}) {
  const [mode, set] = useState<"login" | "register" | "recover">("login");
  const [pending, busy] = useState(false),
    [error, fail] = useState(""),
    [newSession, save] = useState<Session>();
  const action = {
    login: "Sign in",
    register: "Create account",
    recover: "Reset password",
  }[mode];
  async function submit(url: string, data?: object) {
    busy(true);
    fail("");
    try {
      const result = await api<Session>("/" + url, data, undefined, "POST");
      if (result?.recovery) save(result);
      else
        done(url.startsWith("logout") ? { enabled: true, user: null } : result);
    } catch (e) {
      fail(errorText(e));
    } finally {
      busy(false);
    }
  }
  const finish = () =>
    newSession ? done({ user: newSession.user, enabled: true }) : close();
  return (
    <Dialog
      locked={pending}
      close={finish}
      heading={
        newSession
          ? "Save your recovery code"
          : session.user
            ? "Local account"
            : !session.enabled
              ? "Sample workspace"
              : action
      }
    >
      {!session.enabled ? (
        <p>
          Private storage is disabled on this server. Explore public and
          synthetic samples or run the local workspace to import and save data.
        </p>
      ) : newSession ? (
        <>
          <p>
            Keep this one-time code in your password manager. You’ll need it to
            recover your account.
          </p>
          <code className="code">{newSession.recovery}</code>
          <button className="primary" onClick={finish}>
            Continue
          </button>
        </>
      ) : session.user ? (
        <>
          <p>
            Signed in as <strong>{session.user}</strong>. Signing out clears
            this tab’s conversation.
          </p>
          <div className="row">
            <button
              disabled={pending}
              className="outline"
              onClick={() => submit("logout")}
            >
              Sign out
            </button>
            <button disabled={pending} onClick={() => submit("logout-all")}>
              Sign out everywhere
            </button>
          </div>
        </>
      ) : (
        <>
          <p>
            Use a local account to import CSV files and save analyses on this
            computer.
          </p>
          <form
            key={mode}
            onSubmit={(e) => {
              e.preventDefault();
              submit(mode, Object.fromEntries(new FormData(e.currentTarget)));
            }}
          >
            <label>
              Username
              <input
                autoComplete="username"
                minLength={3}
                maxLength={40}
                name="username"
                required
              />
            </label>
            {mode === "recover" && (
              <label>
                Recovery code
                <input autoComplete="off" name="recovery" required />
              </label>
            )}
            <label>
              {mode === "recover" ? "New password" : "Password"}
              <input
                type="password"
                autoComplete={
                  mode === "login" ? "current-password" : "new-password"
                }
                name="password"
                placeholder="At least 12 characters"
                required
                minLength={12}
                maxLength={128}
              />
            </label>
            <button disabled={pending} className="primary">
              <LockKeyhole />
              {action}
            </button>
          </form>
          <div className="row">
            <button
              disabled={pending}
              onClick={() => {
                fail("");
                set(mode === "login" ? "register" : "login");
              }}
            >
              {mode === "login" ? "Create account" : "Back to sign in"}
            </button>
            {mode === "login" && (
              <button
                disabled={pending}
                onClick={() => {
                  fail("");
                  set("recover");
                }}
              >
                Forgot password?
              </button>
            )}
          </div>
        </>
      )}
      {error && <p role="alert">{error}</p>}
    </Dialog>
  );
}
export function Library({
  sources,
  selected,
  choose,
  close,
  upload,
  session,
  signIn,
  refresh,
}: {
  sources: Source[];
  selected: string;
  choose: (s: Source) => void;
  close: () => void;
  upload: boolean;
  session: Session;
  signIn: () => void;
  refresh: () => void;
}) {
  const mounted = useRef(false);
  useLayoutEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);
  const [pending, busy] = useState(false),
    [error, fail] = useState(""),
    [file, pick] = useState<File>(),
    [remove, confirm] = useState<Source>();
  const [sample, preview] = useState<{
    rows: number;
    duplicates: number;
    columns: { name: string; role: string; missing: number }[];
    preview: string[][];
    file: File;
  }>();
  useEffect(() => {
    fail("");
    preview(undefined);
    if (!file) return;
    if (!file.size || file.size > 1048576) {
      fail("Choose a nonempty file up to 1 MiB.");
      return;
    }
    const c = new AbortController(),
      body = new FormData();
    body.set("file", file);
    api<NonNullable<typeof sample>>("/inspect", body, c.signal)
      .then((r) => {
        if (!c.signal.aborted) preview({ ...r, file });
      })
      .catch((e) => {
        if (!c.signal.aborted) fail(errorText(e));
      });
    return () => c.abort();
  }, [file]);
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!file || sample?.file !== file) return;
    if (file.size > 1048576 || !file.size) {
      fail("Choose a nonempty file up to 1 MiB.");
      return;
    }
    const body = new FormData();
    body.set("file", file);
    busy(true);
    fail("");
    try {
      const created = await api<Source>("/datasets", body);
      if (!mounted.current) return;
      choose(created);
      refresh();
    } catch (e) {
      if (mounted.current) fail(errorText(e));
    } finally {
      if (mounted.current) busy(false);
    }
  }
  async function destroy() {
    if (!remove) return;
    busy(true);
    fail("");
    try {
      await api(path(remove.id), undefined, undefined, "DELETE");
      if (selected === remove.id)
        choose(sources.find((s) => s.id === "sample")!);
      refresh();
      close();
    } catch (e) {
      fail(errorText(e));
    } finally {
      busy(false);
    }
  }
  return (
    <Dialog
      locked={pending}
      close={close}
      heading={
        remove ? "Delete dataset?" : upload ? "Import dataset" : "Datasets"
      }
    >
      {remove ? (
        <>
          <p>
            Delete {remove.name} and its saved analyses? This cannot be undone.
          </p>
          <button className="danger" disabled={pending} onClick={destroy}>
            Delete permanently
          </button>
        </>
      ) : (
        <>
          {!upload && (
            <div className="list">
              {sources.map((s) => (
                <div className="row" key={s.id}>
                  <button
                    className="entry"
                    disabled={pending}
                    onClick={() => choose(s)}
                  >
                    <Database />
                    <span>
                      {s.name}
                      <small>
                        {num(s.rows)} rows ·{" "}
                        {s.id === "sample"
                          ? "Public sample"
                          : s.synthetic
                            ? "Synthetic sample"
                            : "Private · " + s.id.slice(0, 6)}
                      </small>
                    </span>
                    {selected === s.id && <Check />}
                  </button>
                  {!s.synthetic && s.id !== "sample" && (
                    <button
                      disabled={pending}
                      aria-label={"Delete " + s.name}
                      onClick={() => confirm(s)}
                    >
                      <Trash2 />
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
          {!session.enabled ? (
            <p>Import is disabled on this public sample server.</p>
          ) : !session.user ? (
            <button className="primary" onClick={signIn}>
              Sign in to import
            </button>
          ) : (
            <form onSubmit={submit}>
              <label
                className="drop"
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => {
                  e.preventDefault();
                  if (pending) return;
                  if (e.dataTransfer.files.length !== 1) {
                    fail("Drop one file at a time.");
                    return;
                  }
                  pick(e.dataTransfer.files[0]);
                  fail("");
                }}
              >
                <UploadCloud /> Drop a CSV or Excel file here
                <small>
                  UTF-8 CSV or one plain XLSX worksheet · up to 1 MiB. Use
                  values without formulas or merged cells.
                </small>
                <input
                  type="file"
                  accept=".csv,.xlsx"
                  disabled={pending}
                  onChange={(e) => {
                    fail("");
                    pick(e.target.files?.[0]);
                  }}
                />
              </label>
              {file && (
                <p>
                  {file.name} · {Math.ceil(file.size / 1024)} KiB
                </p>
              )}
              <small>
                Each import creates a separate private dataset, even when
                filenames match.
              </small>
              {file && !sample && !error && (
                <p role="status">Inspecting columns…</p>
              )}
              {file && sample?.file === file && (
                <div className="preflight">
                  <strong>
                    {num(sample.rows)} rows · {sample.columns.length} fields
                  </strong>
                  <p>
                    {num(sample.columns.reduce((n, c) => n + c.missing, 0))}{" "}
                    blank cells · {num(sample.duplicates)} repeated rows
                  </p>
                  <div
                    className="tableClip"
                    tabIndex={0}
                    role="region"
                    aria-label="Upload preview"
                  >
                    <table>
                      <thead>
                        <tr>
                          {sample.columns.map((c) => (
                            <th key={c.name}>
                              {c.name}
                              <small>{c.role}</small>
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {sample.preview.map((row, i) => (
                          <tr key={i}>
                            {row.map((v, j) => (
                              <td key={j}>{v || "—"}</td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
              <button
                disabled={pending || !file || sample?.file !== file}
                className="primary"
              >
                <UploadCloud />
                {pending ? "Validating…" : "Import file"}
              </button>
            </form>
          )}
        </>
      )}
      {error && <p role="alert">{error}</p>}
    </Dialog>
  );
}
