import assert from "node:assert/strict";
import { isDeepStrictEqual } from "node:util";
import { readFileSync } from "node:fs";
import { runInNewContext, Script } from "node:vm";

const read = (p) => readFileSync(new URL("../" + p, import.meta.url), "utf8");
const rules = read("js/price-rules.js");
const snapshot = JSON.parse(read("data/price_estimates.json"));
const ctx = { window: {} };
runInNewContext(read("js/price-estimates-fallback.js"), ctx);
// Don't emit an actual/expected dump of a rejected file to a public CI log.
assert.ok(isDeepStrictEqual(JSON.parse(JSON.stringify(ctx.window.PRICE_ESTIMATES_FALLBACK)), snapshot),
          "Price fallback differs from the approved snapshot");
console.log("PASS 167 IDs and every JS fallback field equal the public JSON");
const pages = ["catalog-demo.html", "compare.html", "fab-capex.html"].map(read);
for (const p of pages) {
  assert.ok(p.includes('src="js/price-rules.js"'));
  for (const [, script] of p.matchAll(/<script>([\s\S]*?)<\/script>/g)) new Script(script);
}
const [catalog, compare, capex] = pages;
function part(s, a, b) {
  const i = s.indexOf(a), j = s.indexOf(b, i);
  assert.ok(i >= 0 && j > i, a);
  return s.slice(i, j);
}
const price = (lo, hi) => ({ low_usd:lo, high_usd:hi, basis:"category_estimate", as_of:"2026-10" });
const form = (k, est, lang) => {
  const s = k === "card" ? catalog : compare;
  const fmt = part(s, "function formatPriceUSD(", "\n      }") + "\n}";
  const renderer = k === "card"
    ? part(s, "// Price estimate\n", "const record = item.record") + "\nreturn priceBlockHtml;"
    : part(s, "const est = priceEstimates[tool.record_id];", "\n            },");
  return runInNewContext(rules + fmt + "\n(() => {" + renderer + "})()", {
    item:{record_id:"i"}, tool:{record_id:"i"}, priceEstimatesData:{i:est}, priceEstimates:{i:est},
    escapeHtml: String, t:{condition:{},basis:{},basisReported:"Reported",basisEstimate:"Estimate"}, currentLang:lang,
  });
};
const cited = Object.values(snapshot).find(x => x.basis === "reported");
for (const k of ["card", "compare"]) {
  for (const value of [undefined, price(null,1), price(2,null), price(4,1), price(-1,4),
                       price(false,2), price(0,Infinity), {...price(0,0),basis:"unknown"}]) {
    assert.match(form(k, value, "en"), /Price unavailable/);
    assert.match(form(k, value, "zh"), /暂无价格/);
  }
  assert.match(form(k, price(0,0), "en"), /\$0 – \$0/);
  assert.ok(form(k, cited, "en").includes(cited.source_url));
  assert.match(form(k, cited, "en"), /2026 · Public report/);
}
console.log("PASS catalog and comparison: missing / unknown / invalid / zero / provenance in EN + ZH");

const nodes = {};
const get = (id) => nodes[id] ??= { textContent:"", innerHTML:"", style:{},
  classList:{add(){},remove(){}}, value:"", selectedIndex:0, options:[{ text:"Pilot" }] };
for (const [k,v] of Object.entries({"sel-scale":"1", "sel-region":"1", "slider-share":"25", "filter-category":"all"}))
  get(k).value=v;
const appCtx = { document:{getElementById:get}, window:{}, encodeURIComponent };
const src = part(capex, "const I18N = ", "window.onSemiconLanguageChange");
const run = runInNewContext(rules + src +
  "\n(items, lang) => {bomData = items; currentLang = lang; recalculate();}", appCtx);
const row = (a,b,count=1) => ({...price(a,b),tool_id:"x",count,model:"m",category:"other"});
const contents = () => get("bom-tbody").innerHTML;
const label = () => get("price-coverage").textContent;
const visible = yes => {
  for (const id of ["price-scenarios","price-stack","price-breakdowns","model-indicator-banner"])
    assert.equal(get(id).style.display !== "none", yes, id);
};
const real = JSON.parse(read("data/twin_bom_costs.json"));
run(real, "en");
assert.match(label(), /2026-10/);
visible(true);
assert.equal((contents().match(/<tr /g) || []).length, 103);
assert.ok(!contents().includes("Price unavailable"));
run([row(null,20),row(10,20,2)],"en");
assert.match(label(), /1 unpriced.*subtotal only: \$20 – \$40/);
assert.match(contents(), /Price unavailable/);
assert.equal(get("kpi-total-med").textContent, "—");
visible(false);
run([row(null,null), row(1,null)],"zh");
assert.match(label(), /暂无价格/);
assert.doesNotMatch(contents(), /\$0|NaN/);
visible(false);
run([row(0,0),row(null,null,0)], "en");
assert.match(label(), /2026-10/);
visible(true);
assert.match(contents(), /Not deployed/);
assert.equal(get("kpi-total-med").textContent, "$0");
run([], "en");
visible(false);
assert.match(label(), /No active tools/);
run(real, "zh");
visible(true);
assert.match(label(), /2026-10/);
console.log("PASS CapEx: pinned baseline, partial subtotal, all missing, real zero, inactive, empty and recovery");

// Exercise the real DOMContentLoaded loaders and complete inline page scripts, not just formatters.
// Fetch is restricted to in-memory responses from this checkout, or an offline failure.
const catalogRecords = JSON.parse(read("catalog.json"));
const reportedId = Object.keys(snapshot).find(id => snapshot[id].basis === "reported");
const unpricedId = catalogRecords.find(r => !(r.record_id in snapshot)).record_id;
const estimatedId = Object.keys(snapshot).find(id => snapshot[id].basis === "category_estimate");
async function loadPage(page, lang, offline) {
  const elements = new Map();
  const element = id => {
    if (!elements.has(id)) elements.set(id, { textContent: "", innerHTML: "", style: {},
      dataset: { domain: id.split("-").pop() }, setAttribute() {}, addEventListener() {}, classList: { add() {}, remove() {}, toggle() {} }, value: "",
      selectedIndex: 0, options: [{ text: "Pilot" }] });
    return elements.get(id);
  };
  for (const [,id,json] of page.matchAll(/<script id="(embedded-[^"]+)" type="application\/json">([\s\S]*?)<\/script>/g))
    element(id).textContent = json;
  for (const [id,val] of Object.entries({"sel-scale":"1","sel-region":"1","slider-share":"25","filter-category":"all"}))
    element(id).value = val;

  const ids = [reportedId, estimatedId, unpricedId].join(",");
  let init;
  const w = {
    location: { search: "?lang=" + lang + "&compare=" + ids },
    addEventListener(name, fn) { if (name === "DOMContentLoaded") init = fn; }
  };
  const network = new Set();
  const env = {
    window: w, document: { readyState: "loading", getElementById: element },
    URLSearchParams, URL, console: { warn() {}, error() {} },
    async fetch(path) {
      network.add(path);
      if (offline === true) throw new Error("offline test");
      if (offline === "404" && path.startsWith("data/")) return { ok: false, json: async () => ({}) };
      if (!["catalog.json","data/price_estimates.json","data/twin_bom_costs.json"].includes(path))
        throw new Error("Unexpected data request");
      return { ok: true, json: async () => JSON.parse(read(path)) };
    },
  };
  const scripts = [...page.matchAll(/<script(?: src="(js\/(?:catalog-fallback|price-estimates-fallback|price-rules)\.js)")?>([\s\S]*?)<\/script>/g)];
  for (const [,file,code] of scripts) runInNewContext(file ? read(file) : code, env);
  assert.equal(typeof init, "function");
  await init();
  await new Promise(resolve => setImmediate(resolve)); // catalog fetch + render chains
  const missing = lang === "zh" ? "暂无价格" : "Price unavailable";
  if (page === catalog) {
    const html = element("equipment-grid").innerHTML;
    assert.equal((html.match(/class="card-price-val"/g) || []).length, 167);
    assert.equal(html.split(missing).length - 1, catalogRecords.length - 167);
    const cards = html.split('<article class="card">').slice(1);
    assert.equal(cards.length, catalogRecords.length);
    for (const card of cards) {
      const id = card.match(/toggleCompareTool\('([^']+)'/)[1];
      const est = snapshot[id];
      if (!est) { assert.ok(card.includes(missing)); continue; }
      const expected = env.formatPriceUSD(est.low_usd) + " – " + env.formatPriceUSD(est.high_usd) + " USD";
      assert.ok(card.includes(expected) && card.includes("2026 · "), "catalog range or date mismatch");
      if (est.source_url) assert.ok(card.includes(env.escapeHtml(est.source_url)), "catalog citation missing");
    }
  } else if (page === compare) {
    const html = element("table-body").innerHTML;
    assert.equal((html.match(/class="price-range"/g) || []).length, 2);
    assert.ok(html.includes(env.escapeHtml(snapshot[reportedId].source_url)));
    // The existing offline catalog contains 167 FAB records only; OSAT is not in that JS copy.
    if (offline !== true) assert.ok(html.includes(missing));
  } else {
    assert.equal((element("bom-tbody").innerHTML.match(/<tr /g) || []).length, 103);
    assert.ok(element("price-coverage").textContent.includes("2026-10"));
  }
  assert.ok(network.has(page === capex ? "data/twin_bom_costs.json" : "data/price_estimates.json"));
}
for (const page of pages) for (const lang of ["zh","en"]) for (const offline of [false,true,"404"])
  await loadPage(page, lang, offline);
console.log("PASS 18 entry-point cases: catalog, compare and CapEx in EN/ZH with fixture fetch, HTTP 404 and offline fallback");
