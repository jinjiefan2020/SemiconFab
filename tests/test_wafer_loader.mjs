// Run the actual Twin route loader offline. No CDN, browser, or rendering libraries needed.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { Script } from "node:vm";

const read = (path) => readFileSync(new URL("../" + path, import.meta.url), "utf8");
const page = read("twin.html");
const source = read("benchmark/routes.json");
const expected = Object.entries(JSON.parse(source).products).map(([k, v]) => [k, v.route]);
assert.equal(expected.flatMap(([, steps]) => steps).length, 316);
assert.ok(page.includes('id="wafer-route-source"'));
for (const [, code] of page.matchAll(/<script>([\s\S]*?)<\/script>/g)) {
  new Script(code); // compile entire inline application, do not execute 3D or third parties
}
const snippet = (start, end) => {
  const i = page.indexOf(start), j = page.indexOf(end, i);
  assert.ok(i > -1 && j > i, start);
  return page.slice(i, j);
};
const code =
  snippet("const EMBEDDED_WAFER_ROUTES = ", "const EMBEDDED_LAYOUT_TOOLS") +
  "\nlet waferRoutesData = null; const waferLayoutTools = [];\n" +
  snippet("async function readWaferRoutes()", "function computeWaferWaypoints(") +
  "\n(async () => { await Promise.all([loadWaferFollowData(), loadWaferFollowData()]);" +
  "showWaferRouteSource('zh-CN'); return JSON.stringify(waferRoutesData); })()";

for (const mode of ["online", "offline", "404", "html", "truncated", "bad-recipe", "bad-tool", "extra-product"]) {
  let fetches = 0;
  const warnings = [];
  const status = { dataset: {}, classList: { toggle() {} } };
  const mockFetch = async (path) => {
    fetches++;
    assert.equal(path, "benchmark/routes.json");
    if (mode === "offline") throw new Error("test: offline");
    const doc = JSON.parse(source);
    if (mode === "extra-product") doc.products.D = doc.products.A;
    if (mode === "truncated") doc.products.B.route.pop();
    if (mode === "bad-recipe") doc.products.A.route[0].recipe = "REC_CHANGED";
    if (mode === "bad-tool") doc.products.C.route[2].tool_group = "TG00_UNKNOWN";
    return {
      ok: mode !== "404",
      status: mode === "404" ? 404 : 200,
      json: async () => mode === "html" ? JSON.parse("<html>") : doc,
    };
  };
  const result = await new Script(code).runInNewContext({
    document: { getElementById: (id) => id === "wafer-route-source" ? status : null },
    fetch: mockFetch,
    console: { warn: (...args) => warnings.push(args) },
  });
  assert.deepEqual(JSON.parse(result), Object.fromEntries(expected));
  assert.equal(fetches, 1);
  assert.equal(warnings.length, mode === "online" ? 0 : 1);
  assert.equal(status.dataset.source, mode === "online" ? "benchmark" : "embedded");
  assert.match(status.textContent, mode === "online" ? /基准测试/ : /备用数据/);
  console.log(mode + " -> " + status.dataset.source + " / 316 steps / warnings " + warnings.length);
}
