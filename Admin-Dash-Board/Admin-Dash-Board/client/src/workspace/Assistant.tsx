import { Spectral } from "./Spectral";
import { useEffect, useRef, useState } from "react";
import {
  ArrowUp,
  Mic,
  History,
  ArrowUpRight,
  CornerDownRight,
  PanelRightClose,
  SquarePen,
  ShieldCheck,
  MessageSquareText,
} from "lucide-react";
import { Profile, Source, Analysis, num, title } from "./api";
import { Plan } from "./api";
export type Turn = {
  steps?: Analysis[];
  message?: string;
  choices?: string[];
  proposal?: Plan;
  canModel?: boolean;
  q: string;
  a?: Analysis;
  error?: string;
};
export function Assistant({
  source,
  profile,
  turns,
  ask,
  busy,
  reset,
  collapse,
  history,
  review,
  revisit,
}: {
  source: Source;
  profile: Profile;
  turns: Turn[];
  ask: (q: string, model?: boolean) => void;
  history: () => void;
  review: (p: Plan) => void;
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
  const [voice, notice] = useState("");
  const speech = useRef<{ abort: () => void }>();
  useEffect(() => () => speech.current?.abort(), []);
  function dictate() {
    if (speech.current) {
      speech.current.abort();
      return;
    }
    type Recognition = {
      processLocally: boolean;
      lang: string;
      start: () => void;
      abort: () => void;
      onresult: (e: { results: { transcript: string }[][] }) => void;
      onerror: () => void;
      onend: () => void;
    };
    const w = window as unknown as {
      SpeechRecognition?: new () => Recognition;
      webkitSpeechRecognition?: new () => Recognition;
    };
    const Speech = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!Speech || !("processLocally" in Speech.prototype)) {
      notice(
        "On-device speech recognition is unavailable here. Type your question instead.",
      );
      return;
    }
    try {
      const r = new Speech();
      r.processLocally = true;
      r.lang = "en-US";
      r.onresult = (e) => {
        set(e.results[0][0].transcript);
        notice("Review the transcript before sending.");
      };
      r.onerror = () =>
        notice(
          "Check microphone access and the on-device English speech pack.",
        );
      r.onend = () => {
        speech.current = undefined;
        notice((v) => (v === "Listening on device…" ? "" : v));
      };
      r.start();
      speech.current = r;
      notice("Listening on device…");
    } catch {
      notice("Voice input is unavailable in this browser.");
    }
  }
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
        <strong>Artha Lens</strong>
        <button onClick={history} aria-label="Conversation history">
          <History />
        </button>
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
            {["Full analysis", ...profile.suggestions.slice(0, 3)].map((q) => (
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
          turns.map(
            (
              { q, a, error, message, choices, steps, proposal, canModel },
              i,
            ) => (
              <div className="turn" key={i}>
                <div className="query">{q}</div>
                <strong>
                  <img alt="" src="/mark.svg" />
                  Artha
                </strong>
                {error ? (
                  <p role="alert">{error}</p>
                ) : message ? (
                  <>
                    <p>{message}</p>
                    {choices?.map((choice, i) => (
                      <button
                        className="link"
                        key={i}
                        onClick={() => ask(choice)}
                      >
                        {choice}
                      </button>
                    ))}
                    {canModel && (
                      <button className="outline" onClick={() => ask(q, true)}>
                        Propose with local model · send question and schema
                      </button>
                    )}
                    {proposal && (
                      <button
                        className="outline"
                        onClick={() => review(proposal)}
                      >
                        Review {proposal.op} {proposal.measure}{" "}
                        {proposal.group && " by " + proposal.group}
                      </button>
                    )}
                  </>
                ) : a ? (
                  <>
                    {steps?.slice(0, -1).map((step, i) => (
                      <button
                        className="link"
                        key={i}
                        onClick={() => revisit(step)}
                      >
                        Step {i + 1} · {step.answer}
                      </button>
                    ))}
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
            ),
          )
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
            <button
              type="button"
              aria-label="Dictate on device"
              onClick={dictate}
            >
              <Mic />
            </button>
            <small title="Checked plans run on the server.">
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
        <small role="status">
          {voice ||
            (source.id !== "sample" && !source.synthetic
              ? "Last 20 questions saved with this dataset."
              : "Uses the selected dataset only.")}
        </small>
      </div>
    </aside>
  );
}
