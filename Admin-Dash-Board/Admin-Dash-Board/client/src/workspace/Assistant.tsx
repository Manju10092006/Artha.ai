import { Spectral } from "./Spectral";
import { useEffect, useRef, useState } from "react";
import {
  ArrowUp,
  ArrowUpRight,
  CornerDownRight,
  PanelRightClose,
  SquarePen,
  ShieldCheck,
  MessageSquareText,
} from "lucide-react";
import { Profile, Source, Analysis, num, title } from "./api";
export type Turn = { q: string; a?: Analysis; error?: string };
export function Assistant({
  source,
  profile,
  turns,
  ask,
  busy,
  reset,
  collapse,
  revisit,
}: {
  source: Source;
  profile: Profile;
  turns: Turn[];
  ask: (q: string) => void;
  busy: boolean;
  reset: () => void;
  collapse: () => void;
  revisit: (a: Analysis) => void;
}) {
  const [text, set] = useState("");
  const editor = useRef<HTMLTextAreaElement>(null),
    scroll = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const node = scroll.current!;
    node.scrollTop = node.scrollHeight;
  }, [turns, busy]);
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key === "/") {
        e.preventDefault();
        editor.current?.focus();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  const send = () => {
    if (!busy && text.trim()) {
      ask(text.trim());
      set("");
    }
  };
  return (
    <aside aria-label="Artha assistant">
      <div className="row subhead">
        <MessageSquareText />
        <strong>Ask Artha</strong>
        <button
          aria-label="New conversation"
          title="New conversation"
          disabled={busy}
          onClick={() => {
            set("");
            reset();
            editor.current?.focus();
          }}
        >
          <SquarePen />
        </button>
        <button aria-label="Close assistant" onClick={collapse}>
          <PanelRightClose />
        </button>
      </div>
      <div className="thread" ref={scroll} tabIndex={0} role="log">
        {!turns.length ? (
          <div className="hello">
            <Spectral profile={profile} />
            <h2>
              What would you like
              <br />
              to explore?
            </h2>
            <p>
              I can analyze <strong>{source.name}</strong> across{" "}
              {num(profile.rows)} rows and {profile.columns.length} columns.
            </p>
            <h3>Try a question</h3>
            {profile.suggestions.slice(0, 4).map((q) => (
              <button
                disabled={busy}
                key={q}
                className="suggest"
                onClick={() => ask(q)}
              >
                {q}
                <ArrowUpRight />
              </button>
            ))}
          </div>
        ) : (
          turns.map(({ q, a, error }, i) => (
            <div className="turn" key={i}>
              <div className="query">{q}</div>
              <strong>
                <img alt="" src="/mark.svg" />
                Artha
              </strong>
              {error ? (
                <p role="alert">{error}</p>
              ) : a ? (
                <>
                  <p>{a.answer}</p>
                  <button
                    className="link"
                    onClick={() => revisit(a)}
                    disabled={busy}
                  >
                    <CornerDownRight />
                    {title(a, profile.columns)}
                  </button>
                </>
              ) : (
                <p>Calculating…</p>
              )}
            </div>
          ))
        )}
      </div>
      <div className="composer">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            send();
          }}
        >
          <textarea
            ref={editor}
            aria-label="Ask about this dataset"
            placeholder="Ask about your data…"
            maxLength={512}
            value={text}
            onChange={(e) => set(e.target.value)}
            onKeyDown={(e) => {
              if (
                e.key === "Enter" &&
                !e.shiftKey &&
                !e.nativeEvent.isComposing
              ) {
                e.preventDefault();
                send();
              }
            }}
          />
          <div className="row">
            <small title="Questions use built-in calculations. No language model is contacted.">
              <ShieldCheck />
              Built-in analysis
            </small>
            <button
              className="primary"
              aria-label="Send question"
              disabled={busy || !text.trim()}
            >
              <ArrowUp />
            </button>
          </div>
        </form>
        <small>Uses the selected dataset only.</small>
      </div>
    </aside>
  );
}
