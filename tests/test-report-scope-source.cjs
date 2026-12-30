const {readFileSync} = require("node:fs");
const {stripTypeScriptTypes} = require("node:module");
const {createHash} = require("node:crypto");
const {test} = require("node:test");
const assert = require("node:assert/strict");
const source = globalThis.__studioSource ?? readFileSync(process.argv[2] || "Admin-Dash-Board/Admin-Dash-Board/client/src/workspace/Studio.tsx", "utf8");
const start = source.indexOf("const scope = ");
const end = source.indexOf("export function Overview", start);
assert(start >= 0 && end > start, "review the Studio report function boundaries");
const scopeText = source.slice(start, end);
const src = stripTypeScriptTypes(scopeText);
let nodes = [];
// Deliberately minimal synthetic DOM boundary, not a browser or DOM implementation.
const document = { implementation: { createHTMLDocument() {
  const mk = tag => ({ tag, textContent: "", append(x) { nodes.push(x); }, setAttribute() {} });
  return { body: mk("body"), head: mk("head"), createElement: mk, documentElement: {outerHTML: ""} };
}}, createElement(){return {click(){}};} };
const URL = {createObjectURL(){return "blob:fixture"},revokeObjectURL(){}};
const num = v => String(v);
const title = a => a.title;
const unit = () => "";
const show = num;
const api = new Function("document","URL","Blob","setTimeout","num","title","show","unit",src+"\nreturn {sections,exportBrief};")(document,URL,Blob,()=>{},num,title,show,unit);
const rule = value => ({column:"Campus",op:"eq",value});
const east = {title:"Total Units",calculation:"SUM(Units) · Campus = East",used:4,matched:5,plan:{op:"sum",measure:"Units",filters:[rule("East")]},points:[{label:"Total Units",value:43}],notes:[]};
const west = {...east,calculation:"SUM(Units) · Campus = West",used:2,matched:3,plan:{...east.plan,filters:[rule("West")]},points:[{label:"Total Units",value:15}]};
const all = {...east,calculation:"SUM(Units)",used:6,matched:8,plan:{...east.plan,filters:[]}};
const b = {rows:5,missing:0,duplicates:0,scanned:0,findings:[],warnings:[],filters:[rule("East")],metrics:[],charts:[east]};
const s = {name:"Synthetic inventory",rows:8}, p = {columns:[]};
test("overview method neither claims nor implies pins use overview filters",()=>{
 const lines = api.sections(b,s,p).find(section=>section[0]==="Method").slice(1).join(" ");
 assert.match(lines,/overview charts use the selected filters/i);
 assert.doesNotMatch(lines,/All results use the selected filters/i);
 assert.match(lines,/Pinned calculations retain their original filters/i);
});
test("export labels original and unfiltered pin scopes separately",()=>{
 nodes=[]; api.exportBrief(b,s,p,[west,all]);
 const lines=nodes.map(x=>x.textContent);
 assert.equal(lines.filter(x=>x==="Pinned calculation scope: Campus = West").length,1);
 assert.equal(lines.filter(x=>x==="Pinned calculation scope: All records").length,1);
 assert.equal(lines.filter(x=>x==="Pinned calculation scope: Campus = East").length,0);
});
test("export includes matched and used row counts and retains original formula",()=>{
 nodes=[]; api.exportBrief(b,s,p,[west]);
 const lines=nodes.map(x=>x.textContent);
 assert(lines.includes("SUM(Units) · Campus = East · 4 of 5 matching rows used"));
 assert(lines.includes("SUM(Units) · Campus = West · 2 of 3 matching rows used"));
 assert(lines.includes("15")); 
});
console.log("Studio source Git blob",createHash("sha1").update("blob "+Buffer.byteLength(source)+"\0"+source).digest("hex"));
