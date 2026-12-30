const assert = require("node:assert/strict");
const { test } = require("node:test");
const { stripTypeScriptTypes } = require("node:module");
const { readFileSync } = require("node:fs");
const source = globalThis.__dialogSource ?? readFileSync(process.argv[2] || "Admin-Dash-Board/Admin-Dash-Board/client/src/workspace/Dialog.tsx", "utf8");
function fixture() {
  const start = source.indexOf("  const mounted = useRef(false);", source.indexOf("export function Library("));
  const lifecycle = start < 0 ? "" : source.slice(start, source.indexOf("  const [pending", start));
  const a = source.indexOf("  async function submit(e: FormEvent)", source.indexOf("export function Library("));
  const b = source.indexOf("  async function destroy()", a);
  assert(a > 0 && b > a);
  const body = stripTypeScriptTypes(lifecycle + source.slice(a,b)) + "\nreturn submit;";
  const cleanups = [], changes = [], selected = [];
  let refreshed = 0, resolve, reject;
  const pending = new Promise((a,b) => {resolve=a; reject=b;});
  const file = {size: 12};
  const submit = new Function("useRef","useLayoutEffect","file","sample","FormData","busy","fail","api","choose","refresh","errorText", body)(
    initial => ({current: initial}), setup => cleanups.push(setup()), file, {file},
    class {set(){}}, v => changes.push(["busy", v]), v => changes.push(["error",v]),
    () => pending, s => selected.push(s.id), () => refreshed++, e => e.message
  );
  return {submit:()=>submit({preventDefault(){}}), resolve, reject, unmount:()=>cleanups.forEach(c=>c()), selected, changes, refreshCount:()=>refreshed};
}
test("late import success cannot replace current source after Library closes", async () => {
  const f=fixture(), p=f.submit(); f.unmount(); f.resolve({id:"old-request"}); await p;
  assert.deepEqual(f.selected, []); assert.equal(f.refreshCount(),0);
});
test("mounted successful import selects exactly the returned new source", async () => {
  const f=fixture(), p=f.submit(); f.resolve({id:"new-request"}); await p;
  assert.deepEqual(f.selected,["new-request"]); assert.equal(f.refreshCount(),1); assert.deepEqual(f.changes.at(-1), ["busy",false]);
});
test("mounted rejected import preserves current dataset", async () => {
  const f=fixture(), p=f.submit(); f.reject(new Error("Rejected")); await p;
  assert.deepEqual(f.selected, []); assert.equal(f.refreshCount(),0); assert.deepEqual(f.changes.slice(-2), [["error","Rejected"],["busy",false]]);
});
test("late rejection does not mutate closed Library", async () => {
  const f=fixture(), p=f.submit(); f.unmount(); const before=f.changes.slice(); f.reject(new Error("Rejected")); await p;
  assert.deepEqual(f.selected, []); assert.deepEqual(f.changes,before);
});
