import { useEffect, useState } from "react";
import {
  ChevronsUpDown,
  Database,
  Upload,
  UserRound,
  PanelRightOpen,
  Search,
} from "lucide-react";
import { Source, Session, api, useRead, path, Profile } from "./workspace/api";
import { Library, Account } from "./workspace/Dialog";
import { Status } from "./workspace/Inspect";
import { Workspace } from "./workspace/Workspace";

import { Home } from "./workspace/Home";
type Modal = "account" | "datasets" | "upload" | "";
const initial = () =>
  location.pathname === "/upload"
    ? "upload"
    : location.pathname === "/login"
      ? "account"
      : "";
export default function App() {
  const session = useRead<Session>("/session");
  const [generation, refresh] = useState(0);
  useEffect(() => {
    const changed = () => {
      refresh((i) => i + 1);
      session.retry();
    };
    const channel = new BroadcastChannel("artha-account");
    channel.onmessage = changed;
    window.addEventListener("signed-out", changed);
    function check() {
      if (document.visibilityState === "visible")
        api<Session>("/session")
          .then((s) => {
            if (s.user !== session.value?.user) changed();
          })
          .catch(changed);
    }
    document.addEventListener("visibilitychange", check);
    return () => {
      channel.close();
      window.removeEventListener("signed-out", changed);
      document.removeEventListener("visibilitychange", check);
    };
  }, [session.value]);
  return session.value ? (
    <Shell
      key={generation}
      session={session.value}
      refresh={() => {
        const c = new BroadcastChannel("artha-account");
        c.postMessage("changed");
        c.close();
        refresh((i) => i + 1);
        session.retry();
      }}
    />
  ) : (
    <Status error={session.error} retry={session.retry} />
  );
}
function Shell({
  session,
  refresh,
}: {
  session: Session;
  refresh: () => void;
}) {
  const [modal, show] = useState<Modal>(initial);
  const sources = useRead<Source[]>("/datasets");
  const [active, select] = useState<Source>();
  const [assistant, toggle] = useState(
    matchMedia("(min-width: 1000px)").matches,
  );
  const [command, open] = useState(false);
  const source =
    active ||
    sources.value?.find(
      (s) => s.id === sessionStorage.getItem("artha-source"),
    ) ||
    sources.value?.[0];
  function choose(s: Source) {
    if (source && source.id !== s.id && location.pathname !== "/")
      history.replaceState({}, "", "/chat");
    select(s);
    sessionStorage.setItem("artha-source", s.id);
    close();
    open(false);
  }
  function close() {
    show("");
    if (initial()) history.replaceState({}, "", "/chat");
  }
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() === "k" && (e.ctrlKey || e.metaKey)) {
        e.preventDefault();
        if (!document.querySelector("dialog[open]")) open(true);
      }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);
  const [home, landing] = useState(location.pathname === "/");
  useEffect(() => {
    const change = () => {
      landing(location.pathname === "/");
      show(initial());
      open(false);
    };
    window.addEventListener("popstate", change);
    return () => window.removeEventListener("popstate", change);
  }, []);
  if (home)
    return (
      <Home
        local={session.enabled}
        enter={(s, upload) => {
          if (s) choose(s);
          history.pushState({}, "", upload ? "/upload" : "/chat");
          window.scrollTo(0, 0);
          landing(false);
          show(upload ? "upload" : "");
        }}
      />
    );
  return (
    <div className="app">
      <header className="top">
        <a className="brand" href="/" title="Home">
          <img src="/mark.svg" alt="" />
          Artha<span>AI</span>
        </a>
        <button
          className="dataset"
          onClick={() => show("datasets")}
          aria-label={"Datasets, " + (source?.name || "Loading")}
        >
          <Database />
          <span>{source?.name || "Datasets"}</span>
          <ChevronsUpDown />
        </button>
        {source && (
          <span className="tag">
            {source.id === "sample"
              ? "Sample"
              : source.synthetic
                ? "Synthetic"
                : "Private"}
          </span>
        )}
        <div className="spacer" />
        <button
          className="commands"
          onClick={() => open(true)}
          aria-label="Command menu Ctrl K"
        >
          <Search />
          <kbd>Ctrl K</kbd>
        </button>
        {session.enabled && (
          <button
            className="outline import"
            aria-label="Import CSV or Excel"
            onClick={() => show("upload")}
          >
            <Upload />
            <span>Import CSV or Excel</span>
          </button>
        )}
        <button
          aria-label={
            session.user
              ? "Local account " + session.user.slice(0, 2)
              : session.enabled
                ? "Sign in"
                : "About sample mode"
          }
          onClick={() => show("account")}
          className={session.user ? "avatar" : "signin"}
        >
          {session.user ? (
            session.user.slice(0, 2).toUpperCase()
          ) : (
            <>
              <UserRound />
              <span>{session.enabled ? "Sign in" : "Sample mode"}</span>
            </>
          )}
        </button>
        {!assistant && (
          <button aria-label="Open assistant" onClick={() => toggle(true)}>
            <PanelRightOpen />
          </button>
        )}
      </header>
      {source ? (
        <Document
          key={source.id}
          {...{ session, source, assistant, toggle, command, open }}
          choose={(s) => {
            choose(s);
            sources.retry();
          }}
          signIn={() => show("account")}
          library={() => show("datasets")}
        />
      ) : (
        <Status error={sources.error} retry={sources.retry} />
      )}
      {modal === "account" || (modal === "upload" && !session.user) ? (
        <Account
          session={session}
          close={close}
          done={(s) => {
            const upload = !!s.user && modal === "upload";
            if (upload) history.replaceState({}, "", "/upload");
            if (!s.user) {
              sessionStorage.removeItem("artha-source");
              history.replaceState({}, "", "/chat");
            }
            if (!upload) close();
            refresh();
          }}
        />
      ) : modal && source && sources.value ? (
        <Library
          sources={sources.value}
          selected={source.id}
          choose={choose}
          close={close}
          upload={modal === "upload"}
          session={session}
          signIn={() => show("account")}
          refresh={sources.retry}
        />
      ) : null}
    </div>
  );
}
function Document(
  props: Omit<React.ComponentProps<typeof Workspace>, "profile">,
) {
  const profile = useRead<Profile>(path(props.source.id));
  return profile.value ? (
    <Workspace {...props} profile={profile.value} />
  ) : (
    <Status error={profile.error} retry={profile.retry} />
  );
}
