import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { createHash } from "node:crypto";
import { pathToFileURL } from "node:url";
import { listURL, packageURL, readIndex, routeFor, searchIndex } from "../catalog.mjs";

const site = path => readFile(new URL("../" + path, import.meta.url), "utf8");
const indexPath = process.env.REGISTRY_INDEX ? pathToFileURL(process.env.REGISTRY_INDEX) : new URL("../index.json", import.meta.url);
const published = JSON.parse(await readFile(indexPath, "utf8"));
const base = {
  id: "first",
  name: "tally",
  kind: "library",
  summary: "Count rows in a table.",
  version: "1.0.0",
  license: "MIT",
  author: "Outside Authors",
  author_url: "https://example.org/team",
  source: "https://example.org/source",
  docs: "https://example.org/docs",
  tags: ["records", "café"],
  depends: [],
  install: "install example",
  usage: "example",
};
const index = (...packages) => ({ schema: "rattlestack-index/1", packages });
const search = searchIndex(readIndex(index(
  base,
  { ...base, id: "second", name: "analyze", summary: "Tally statistics.", kind: "tool", tags: ["count"], author: "Other" },
  { ...base, id: "third", name: "tally-times", kind: "example", tags: ["time"] },
)));
const ids = filters => search(filters).items.map(item => item.id);

test("every published package has a stable, direct route and linked dependencies", () => {
  const packages = readIndex(published);
  assert.equal(packages.size, published.packages.length);
  for (const item of packages.values()) {
    assert.equal(packages.get(routeFor(packageURL(item.id)).id), item);
    for (const id of item.depends) assert.ok(packages.has(id), item.id + " references " + id);
  }
});

test("catalog links resolve to the correct module version and both hashes match", async () => {
  for (const item of readIndex(published).values()) {
    if (!item.module || !published.modules) {
      assert.equal(item.catalog, null);
      continue;
    }
    const content = await readFile(new URL(item.catalog.href, indexPath));
    assert.equal(createHash("sha256").update(content).digest("hex"), item.catalog.sha256);
    const catalog = JSON.parse(content);
    assert.equal(catalog.module, item.module);
    assert.equal(catalog.version, item.version);
    assert.equal(catalog.sha256, item.artifact.sha256);
    assert.equal(catalog.url, item.artifact.url);
    assert.equal(catalog.libraries[item.name].label, item.target);
  }
});

test("a withdrawn, mismatched or unsafe module reference cannot produce an install page", () => {
  const entry = { ...base, module: "module" };
  const metadata = {
    source: entry.source,
    versions: { "1.0.0": { exports: [entry.name], catalog_sha256: "a".repeat(64) } },
    yanked: {},
  };
  const payload = { ...index(entry), modules: { module: metadata } };
  assert.equal(readIndex(payload).get(entry.id).catalog.href, "./modules/module/1.0.0/catalog.json");
  assert.throws(() => readIndex({ ...payload, packages: [{ ...entry, name: "mismatch" }] }));
  assert.throws(() => readIndex({ ...payload, packages: [{ ...entry, module: "../module" }] }));
  assert.throws(() => readIndex({ ...payload, packages: [{ ...entry, source: "https://example.org/other" }] }));
  metadata.yanked["1.0.0"] = "Withdrawn";
  assert.throws(() => readIndex(payload));
});

test("shareable search and package paths round-trip special characters", () => {
  const state = { q: "x #1 ? + µ & 🐍", tag: "f# +", kind: "tool", sort: "desc" };
  assert.deepEqual(routeFor(listURL(state)), { page: "list", ...state });
  assert.deepEqual(routeFor(packageURL("sample/a?b")), { page: "package", id: "sample/a?b" });
  assert.equal(routeFor("#/packages/%ZZ").page, "missing");
  assert.equal(routeFor("#/publish").page, "publish");
  assert.equal(routeFor("#/about").page, "about");
  assert.equal(routeFor("#/misspelled").page, "missing");
  assert.equal(listURL(routeFor("#/?kind=other&sort=unsupported")), "#/");
  assert.equal(routeFor("").page, "list");
});

test("terms match across fields, ignore case, and normalize Unicode", () => {
  assert.deepEqual(ids({ q: "  OUTSIDE   ROWS  tally" }), ["first", "third"]);
  assert.deepEqual(ids({ q: "CaFe\u0301" }), ["first"]);
  assert.deepEqual(ids({ q: "third" }), ["third"]);
  assert.deepEqual(ids({ q: "absent" }), []);
  assert.deepEqual(ids({ q: ".*" }), []);
});

test("exact names outrank prefixes and descriptions and explicit sort wins", () => {
  assert.deepEqual(ids({ q: "tally" }), ["first", "third", "second"]);
  assert.deepEqual(ids({ q: "tally", sort: "asc" }), ["second", "first", "third"]);
  assert.deepEqual(ids({ sort: "desc" }), ["third", "first", "second"]);
});

test("counts include all matching kinds while results reflect the selected type and tag", () => {
  const { items, counts } = search({ q: "count", kind: "tool" });
  assert.deepEqual(items.map(item => item.id), ["second"]);
  assert.equal(counts.get(""), 3);
  assert.equal(counts.get("library"), 1);
  assert.equal(counts.get("example"), 1);
  assert.deepEqual(ids({ tag: "rec" }), []);
  assert.deepEqual(ids({ tag: "records", kind: "library", q: "authors" }), ["first"]);
  assert.deepEqual(ids({ tag: "records", kind: "tool" }), []);
});

test("rejects malformed metadata and unsafe destinations before creating any links", () => {
  assert.throws(() => readIndex({ schema: "unknown", packages: [] }));
  assert.throws(() => readIndex(index(base, base)));
  for (const invalid of [
    { author_url: "javascript:alert(1)" }, { docs: "data:text/html,test" },
    { source: "https://user:password@example.org/" }, { tags: [null] }, { depends: null },
    { evidence: { label: "Example", url: "http://example.org", scope: "Example" } },
    { artifact: { url: base.source, sha256: "truncated" } },
    { artifact: { url: "javascript:void(0)", sha256: "a".repeat(64) } },
    { install_note: {} }, { usage_note: [] },
  ]) {
    assert.throws(() => readIndex(index({ ...base, ...invalid })));
  }
});

test("the page loads only relative scripts, styles, images and data", async () => {
  const html = await site("index.html");
  const files = [...html.matchAll(/<(?:link|script|img)\b[^>]*?(?:src|href)="([^"]+)"/g)].map(m => m[1]);
  assert.ok(files.includes("./app.js"));
  for (const path of files) {
    assert.match(path, /^\.\//);
    assert.ok((await site(path)).length > 0);
  }
  const js = await site("app.js");
  assert.ok(js.includes('fetch("./index.json")'));
  assert.doesNotMatch(js, /innerHTML|outerHTML|insertAdjacentHTML|document\.write/);
});
