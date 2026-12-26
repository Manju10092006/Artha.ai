import { useState } from "react";
import { Plus, X } from "lucide-react";
import {
  Plan,
  Filter,
  Profile,
  ops,
  Analysis,
  api,
  path,
  errorText,
} from "./api";
import { Dialog } from "./Dialog";
export function Builder({
  profile,
  id,
  initial,
  close,
  done,
}: {
  profile: Profile;
  id: string;
  initial: Plan;
  close: () => void;
  done: (a: Analysis) => void;
}) {
  const [plan, set] = useState(initial),
    [error, fail] = useState(""),
    [pending, busy] = useState(false);
  const cols = profile.columns;
  const numeric = cols.filter((c) => c.role === "measure");
  const eligible = plan.op === "distinct" ? cols : numeric;
  const isDate = (s: string | null) =>
    cols.find((c) => c.name === s)?.role === "date";
  const patch = (p: Partial<Plan>) => set({ ...plan, ...p });
  function rule(i: number, r: Partial<Filter>) {
    patch({
      filters: plan.filters.map((f, k) => (k === i ? { ...f, ...r } : f)),
    });
  }
  return (
    <Dialog heading="Edit analysis" locked={pending} close={close}>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          busy(true);
          fail("");
          try {
            done(await api<Analysis>(path(id) + "/analyze", { plan }));
          } catch (e) {
            fail(errorText(e));
          } finally {
            busy(false);
          }
        }}
      >
        <div className="fields">
          <label>
            Calculation
            <select
              value={plan.op}
              onChange={(e) => {
                const op = e.target.value as Plan["op"],
                  list = op === "distinct" ? cols : numeric;
                const measure =
                  op === "count"
                    ? null
                    : (
                        list.find((c) => c.name === plan.measure) ||
                        list.find((c) => c.name !== plan.group) ||
                        list[0]
                      ).name;
                patch({
                  op,
                  measure,
                  ...(measure === plan.group ? { group: null } : {}),
                });
              }}
            >
              {Object.entries(ops)
                .filter(
                  ([op]) =>
                    numeric.length || ["count", "distinct"].includes(op),
                )
                .map(([v, l]) => (
                  <option key={v} value={v}>
                    {l}
                  </option>
                ))}
            </select>
          </label>
          {plan.op !== "count" && (
            <label>
              Field
              <select
                value={plan.measure!}
                onChange={(e) =>
                  patch({
                    measure: e.target.value,
                    ...(e.target.value === plan.group ? { group: null } : {}),
                  })
                }
              >
                {eligible.map((c) => (
                  <option key={c.name}>{c.name}</option>
                ))}
              </select>
            </label>
          )}
          <label>
            Group by
            <select
              value={plan.group || ""}
              onChange={(e) =>
                patch({
                  group: e.target.value || null,
                  sort: isDate(e.target.value) ? "natural" : "desc",
                  grain: isDate(e.target.value) ? "month" : "day",
                })
              }
            >
              <option value="">All rows together</option>
              {cols
                .filter((c) => c.name !== plan.measure)
                .map((c) => (
                  <option key={c.name}>{c.name}</option>
                ))}
            </select>
          </label>
          {isDate(plan.group) && (
            <label>
              Interval
              <select
                value={plan.grain}
                onChange={(e) =>
                  patch({ grain: e.target.value as Plan["grain"] })
                }
              >
                {["day", "month", "year"].map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </select>
            </label>
          )}
          {plan.group && (
            <>
              <label>
                Order
                <select
                  value={plan.sort}
                  onChange={(e) =>
                    patch({ sort: e.target.value as Plan["sort"] })
                  }
                >
                  <option value="natural">Group ascending</option>
                  <option value="desc">Highest first</option>
                  <option value="asc">Lowest first</option>
                </select>
              </label>
              <label>
                Group limit
                <input
                  type="number"
                  min={1}
                  max={100}
                  required
                  value={plan.limit || ""}
                  onChange={(e) => patch({ limit: Number(e.target.value) })}
                />
              </label>
            </>
          )}
        </div>
        <strong>Filters · match all</strong>
        {plan.filters.map((f, i) => {
          const col = cols.find((c) => c.name === f.column)!;
          return (
            <div className="rule" key={i}>
              <select
                aria-label={"Filter column " + (i + 1)}
                value={f.column}
                onChange={(e) =>
                  rule(i, { column: e.target.value, value: "", op: "eq" })
                }
              >
                {cols.map((c) => (
                  <option key={c.name}>{c.name}</option>
                ))}
              </select>
              <select
                aria-label={"Comparison " + (i + 1)}
                value={f.op}
                onChange={(e) =>
                  rule(i, { op: e.target.value as Filter["op"] })
                }
              >
                <option value="eq">Equals</option>
                <option value="ne">Does not equal</option>
                <option value="contains">Contains</option>
                <option value="missing">Is blank</option>
                {["date", "measure"].includes(col.role) && (
                  <>
                    <option value="gt">Greater than</option>
                    <option value="lt">Less than</option>
                  </>
                )}
              </select>
              {f.op !== "missing" && (
                <input
                  aria-label={"Filter value " + (i + 1)}
                  placeholder={
                    col.role === "date"
                      ? "YYYY-MM-DD"
                      : col.examples[0] || "Value"
                  }
                  maxLength={256}
                  required
                  value={f.value}
                  onChange={(e) => rule(i, { value: e.target.value })}
                />
              )}
              <button
                type="button"
                aria-label="Remove filter"
                onClick={() =>
                  patch({ filters: plan.filters.filter((_, k) => i !== k) })
                }
              >
                <X />
              </button>
            </div>
          );
        })}
        {plan.filters.length < 4 && (
          <button
            type="button"
            className="outline"
            onClick={() =>
              patch({
                filters: [
                  ...plan.filters,
                  { column: cols[0].name, op: "eq", value: "" },
                ],
              })
            }
          >
            <Plus />
            Add filter
          </button>
        )}
        {error && <p role="alert">{error}</p>}
        <button className="primary" disabled={pending}>
          Run analysis
        </button>
      </form>
    </Dialog>
  );
}
