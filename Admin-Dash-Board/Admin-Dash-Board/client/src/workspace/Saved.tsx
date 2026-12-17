import { useState } from "react";
import { Trash2, Bookmark } from "lucide-react";
import { Analysis, path, api, Source, Saved, useRead, errorText } from "./api";
import { Dialog } from "./Dialog";
import { Status } from "./Inspect";
export function Bookmarks({
  source,
  save,
  close,
  done,
}: {
  source: Source;
  save?: Analysis;
  close: () => void;
  done: (a: Analysis) => void;
}) {
  const url = path(source.id) + "/saved";
  const { value, retry, error } = useRead<Saved[]>(url);
  const [pending, busy] = useState(false),
    [message, fail] = useState(""),
    [saved, success] = useState(false);
  async function run(fn: () => Promise<void>) {
    busy(true);
    fail("");
    try {
      await fn();
    } catch (e) {
      fail(errorText(e));
    } finally {
      busy(false);
    }
  }
  return (
    <Dialog
      locked={pending}
      heading={save && !saved ? "Save analysis" : "Saved analyses"}
      close={close}
    >
      <p>{source.name} · Saved calculations run again when opened.</p>
      {save && !saved ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const name = new FormData(e.currentTarget).get("title");
            run(async () => {
              await api(url, { title: name, plan: save.plan });
              success(true);
              retry();
            });
          }}
        >
          <label>
            Name
            <input
              name="title"
              defaultValue={save.title.slice(0, 160)}
              maxLength={160}
              required
            />
          </label>
          <button className="primary" disabled={pending}>
            Save analysis
          </button>
        </form>
      ) : !value ? (
        <Status error={error} retry={retry} />
      ) : (
        <div className="list">
          {saved && <p role="status">Analysis saved.</p>}
          {!value.length && <p>No saved analyses for this dataset yet.</p>}
          {value.map((s) => (
            <div className="row" key={s.id}>
              <button
                disabled={pending}
                className="entry"
                onClick={() =>
                  run(async () =>
                    done(
                      await api<Analysis>(path(source.id) + "/analyze", {
                        plan: s.plan,
                      }),
                    ),
                  )
                }
              >
                <Bookmark />
                {s.title}
              </button>
              <button
                disabled={pending}
                aria-label={"Remove " + s.title}
                onClick={() =>
                  run(async () => {
                    await api(url + "/" + s.id, undefined, undefined, "DELETE");
                    retry();
                  })
                }
              >
                <Trash2 />
              </button>
            </div>
          ))}
        </div>
      )}
      {message && <p role="alert">{message}</p>}
    </Dialog>
  );
}
