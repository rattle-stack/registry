// Directory logic is independent of the DOM and can be tested offline.
export const kinds = new Map([
  ["library", ["Library", "Libraries"]],
  ["tool", ["Tool", "Tools"]],
  ["example", ["Example", "Examples"]],
]);

function isText(value) {
  return typeof value === "string" && value.trim().length > 0;
}

function https(value) {
  if (!isText(value)) return false;
  try {
    const url = new URL(value);
    return url.protocol === "https:" && !url.username && !url.password;
  } catch {
    return false;
  }
}

// The same archive and catalog can back several independently selected exports.
function catalogFor(index, item) {
  if (!item.module || !index.modules) return null;
  const module = index.modules[item.module];
  const release = module?.versions?.[item.version];
  if (!/^[a-z][a-z0-9_.-]*$/.test(item.module) || !/^\d+\.\d+\.\d+$/.test(item.version)
    || !Array.isArray(release?.exports) || !release.exports.includes(item.name)
    || !/^[a-f0-9]{64}$/.test(release.catalog_sha256) || module.source !== item.source
    || Object.hasOwn(module.yanked ?? {}, item.version)) {
    throw new Error("Invalid catalog for this export.");
  }
  return {
    href: "./modules/" + item.module + "/" + item.version + "/catalog.json",
    sha256: release.catalog_sha256,
  };
}

// Treat metadata as data, including on copies of the site served from a fork.
// Validation of release provenance and package policy belongs to the registry.
export function readIndex(index) {
  if (index?.schema !== "rattlestack-index/1" || !Array.isArray(index.packages)) {
    throw new Error("Unsupported package index.");
  }
  const byId = new Map();
  for (const item of index.packages) {
    if (!item || !kinds.has(item.kind) || byId.has(item.id)
      || ![item.id, item.name, item.summary, item.version, item.author, item.license].every(isText)
      || ![item.author_url, item.source, item.docs].every(https)
      || ![item.tags, item.depends].every(values => Array.isArray(values) && values.every(isText))
      || ![item.usage, item.install, item.usage_note, item.install_note, item.module, item.target]
        .every(value => value == null || typeof value === "string")
      || (item.evidence != null && (!isText(item.evidence.label) || !isText(item.evidence.scope)
        || !https(item.evidence.url)))
      || (item.artifact != null && (!https(item.artifact.url) || !isText(item.artifact.sha256)
        || !/^[a-f0-9]{64}$/i.test(item.artifact.sha256)))) {
      throw new Error("Invalid or duplicate package entry.");
    }
    byId.set(item.id, { ...item, catalog: catalogFor(index, item) });
  }
  return byId;
}

export function routeFor(hash) {
  const path = hash.split("?")[0];
  if (!path || path === "#/" || path === "#") {
    const params = new URLSearchParams(hash.slice(path.length + 1));
    const kind = params.get("kind");
    const sort = params.get("sort");
    return {
      page: "list",
      q: params.get("q") || "",
      tag: params.get("tag") || "",
      kind: kinds.has(kind) ? kind : "",
      sort: sort === "asc" || sort === "desc" ? sort : "",
    };
  }
  if (path === "#/publish" || path === "#/about") return { page: path.slice(2) };
  if (path.startsWith("#/packages/")) {
    try {
      return { page: "package", id: decodeURIComponent(path.slice(11)) };
    } catch {
      // A malformed percent escape in a shared URL gets the normal missing page.
    }
  }
  return { page: "missing" };
}

export function listURL({ q, kind, tag, sort } = {}) {
  const params = new URLSearchParams();
  if (q?.trim()) params.set("q", q);
  if (kinds.has(kind)) params.set("kind", kind);
  if (tag) params.set("tag", tag);
  if (sort === "asc" || sort === "desc") params.set("sort", sort);
  return params.toString() ? "#/?" + params : "#/";
}

export function packageURL(id) {
  return "#/packages/" + encodeURIComponent(id);
}

const fold = value => value.normalize("NFKC").toLowerCase();
const byName = new Intl.Collator("en", { sensitivity: "base", numeric: true });
const compare = (a, b) => byName.compare(a.name, b.name) || byName.compare(a.id, b.id);

export function searchIndex(packages) {
  // Normalize searchable fields once, then rank in one pass per keystroke.
  const entries = Array.from(packages.values(), item => ({
    item,
    name: fold(item.name),
    tags: item.tags.map(fold),
    fields: fold([item.id, item.author, item.summary, item.module, item.target, item.kind].join(" ")),
  }));

  return ({ q = "", tag = "", kind = "", sort = "" } = {}) => {
    const terms = fold(q).split(/\s+/).filter(Boolean);
    const counts = new Map([["", 0]]);
    const matches = [];
    for (const { item, name, tags, fields } of entries) {
      if (tag && !tags.includes(fold(tag))) continue;
      let rank = 0;
      for (const term of terms) {
        if (name === term) rank += 10;
        else if (name.startsWith(term)) rank += 6;
        else if (name.includes(term) || tags.includes(term)) rank += 4;
        else if (tags.some(value => value.includes(term)) || fields.includes(term)) rank++;
        else {
          rank = -1;
          break;
        }
      }
      if (rank < 0) continue;
      counts.set("", counts.get("") + 1);
      counts.set(item.kind, (counts.get(item.kind) || 0) + 1);
      if (!kind || kind === item.kind) matches.push({ item, rank });
    }
    matches.sort((a, b) => {
      if (!sort && a.rank !== b.rank) return b.rank - a.rank;
      return compare(a.item, b.item) * (sort === "desc" ? -1 : 1);
    });
    return { items: matches.map(hit => hit.item), counts };
  };
}
