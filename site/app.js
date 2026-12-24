import { consumers, inventoryText, kinds, listURL, packageURL, readIndex, routeFor, searchIndex } from "./catalog.mjs";

const main = document.querySelector("main");
const announcement = document.querySelector("#announcement");
const registry = "https://github.com/rattle-stack/registry";
const authorGuide = registry + "/blob/main/CONTRIBUTING.md";
const proposal = registry + "/issues/new?template=package.yml";
const roadmap = "https://github.com/rattle-stack/core/issues/9";
const upstream = "https://github.com/anthropics/rattle";
const publicDirectory = "https://rattle-stack.github.io/registry/";
const icons = {
  search: "M17 10.5a6.5 6.5 0 1 1-13 0 6.5 6.5 0 1 1 13 0ZM15 15l6 6",
  clear: "M6 6l12 12M6 18 18 6",
  library: "M12 3 2 8l10 5 10-5-10-5ZM2 12l10 5 10-5M2 16l10 5 10-5",
  tool: "M4 4h16a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1ZM7 9l3 3-3 3m6 0h4",
  example: "M7 7l-5 5 5 5m10-10 5 5-5 5M14 4l-4 16",
  back: "M10 5l-7 7 7 7M4 12h17",
  next: "M14 5l7 7-7 7M20 12H3",
  external: "M6 18 18 6M7 6h11v11",
  down: "m6 9 6 6 6-6",
  copy: "M9 8h10a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1H9a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1ZM15 5V3H4v13h1",
  link: "m9 15 6-6M8 10l-3 3a4.25 4.25 0 0 0 6 6l3-3M10 8l3-3a4.25 4.25 0 0 1 6 6l-3 3",
  done: "M4 13l5 5L20 6",
};

function icon(name, size = 18) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("width", size);
  svg.setAttribute("height", size);
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("class", "icon");
  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", icons[name]);
  svg.append(path);
  return svg;
}

// All public metadata, commands and search terms are inserted as text nodes.
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attrs)) {
    if (value != null) node.setAttribute(name, value);
  }
  node.append(...children.flat(Infinity).filter(value => value != null));
  return node;
}

const div = (name, ...children) => el("div", { class: name }, ...children);
const link = (href, text, style) => el("a", { href, class: style }, text);
const outside = (href, text, style = "") => link(href, [text, icon("external", 15)], "external " + style);
const heading = text => el("h2", {}, text);
const paragraph = (...text) => el("p", {}, ...text);
const muted = text => el("span", { class: "muted" }, text);
const code = text => el("code", {}, text);
const version = item => el("span", { class: "version" }, el("span", { class: "sr-only" }, "Version "), item.version);
const author = item => el("a", {
  href: item.author_url, class: "external author", "aria-label": item.author + " (author)",
}, item.author, icon("external", 15));
const back = (href, text) => link(href, [icon("back", 16), text], "back");

function tags(item) {
  return div("tags", item.tags.map(tag => el("a", {
    href: listURL({ tag }), class: "tag", "aria-label": "Packages tagged " + tag,
  }, tag)));
}

function listingKind(item) {
  const kind = kinds.get(item.kind)[0];
  return item.module ? kind + " export" : kind;
}

function selector(item) {
  if (!item.module) return version(item);
  const pin = code(item.id + "@" + item.version);
  return div("selector", pin, copyButton(pin, "selector " + pin.textContent));
}

function row(item) {
  return el("li", { class: "result" },
    div("glyph " + item.kind, icon(item.kind, 23)),
    div("description",
      div("identity",
        el("h2", {}, link(packageURL(item.id), item.name, "package-name")),
        selector(item), muted([listingKind(item), item.module ? code(item.module) : null])),
      paragraph(item.summary), tags(item)),
    div("credit", author(item), muted(item.license)),
    icon("next", 21));
}

let packages;
let search;
let currentPage;
let lastList = "#/";
let lastRow;
let listScroll = 0;

function shortcuts() {
  const cli = packages.get("rattle-init");
  const [setup, game] = cli?.guides ?? [];
  return el("nav", { class: "shortcuts", "aria-label": "Getting started" },
    setup ? outside(setup.url, setup.label) : cli && link(packageURL(cli.id), "Get the CLI"),
    packages.has("core-binary") ? link(packageURL("core-binary"), "Read a packet") : null,
    game && outside(game.url, game.label),
    outside(roadmap, "Roadmap"));
}

function directory(state) {
  const input = el("input", {
    id: "search", type: "search", placeholder: "Search by name, tag or author",
    "aria-label": "Search packages by name, description, tag or author",
    "aria-keyshortcuts": "/", autocomplete: "off", autocapitalize: "off", spellcheck: "false",
  });
  input.value = state.q;
  const clear = el("button", { type: "button", class: "clear", "aria-label": "Clear search" }, icon("clear", 20));
  const shortcut = el("kbd", { "aria-hidden": "true" }, "/");
  const form = el("form", { role: "search", class: "search" }, icon("search", 24), input, clear, shortcut);
  const hero = div("hero",
    div("wrap search-heading",
      div("find", el("h1", {}, "Packages for ", el("em", {}, "Rattle")), form,
        el("p", { class: "inventory" }, inventoryText(packages))),
      el("img", { src: "./assets/layers.svg", width: 426, height: 228, alt: "" })));
  const filters = el("nav", { class: "filters", "aria-label": "Package type" });
  const sort = el("select", { "aria-label": "Sort packages" },
    el("option", { value: "" }, "Best match"),
    el("option", { value: "asc" }, "Name A–Z"),
    el("option", { value: "desc" }, "Name Z–A"));
  sort.value = state.sort;
  const controls = div("controls", filters, el("label", { class: "sort" }, "Sort by ", sort, icon("down", 15)));
  const results = div("results");
  const activeTag = div("active-tag");
  const total = el("p", { role: "status", class: "sr-only" });

  function update() {
    lastList = listURL(state);
    clear.hidden = !state.q;
    shortcut.hidden = Boolean(state.q);
    const { items, counts } = search(state);
    const filter = (kind, name) => el("a", {
      href: listURL({ ...state, kind }),
      "aria-current": state.kind === kind ? "true" : null,
    }, name, el("span", {}, String(counts.get(kind) || 0)));
    filters.replaceChildren(filter("", "All"),
      ...Array.from(kinds, ([kind, names]) => filter(kind, names[1])));
    if (state.tag) {
      activeTag.replaceChildren("Tagged ", el("a", {
        href: listURL({ ...state, tag: "" }), "aria-label": "Remove tag " + state.tag,
      }, state.tag, icon("clear", 15)));
    }
    total.textContent = items.length + (items.length === 1 ? " listing" : " listings") + " found";
    if (items.length) {
      results.replaceChildren(el("ul", { class: "package-list" }, items.map(row)));
    } else {
      results.replaceChildren(div("empty",
        heading("No matching listings"),
        paragraph("Try a different word or remove a filter."),
        link("#/", "Clear all filters", "button")));
    }
  }

  function refine() {
    state.q = input.value;
    state.sort = sort.value;
    history.replaceState(null, "", listURL(state));
    update();
  }

  input.addEventListener("input", refine);
  sort.addEventListener("change", refine);
  clear.addEventListener("click", () => {
    input.value = "";
    refine();
    input.focus();
  });
  form.addEventListener("submit", event => {
    event.preventDefault();
    results.querySelector("a")?.focus();
  });
  update();
  return [hero, div("wrap directory", shortcuts(), controls, activeTag, total, results,
    div("contribute", heading("Built a package for Rattle?"),
      link("#/publish", ["List your package", icon("next", 17)], "button")))];
}

function copyButton(node, what, isLink = false) {
  const label = () => isLink ? [icon("link", 16), "Copy link"] : [icon("copy", 15), "Copy"];
  const button = el("button", {
    type: "button", class: isLink ? "copy-link" : "copy", "aria-label": "Copy " + what,
  }, label());
  let reset;
  button.addEventListener("click", async () => {
    clearTimeout(reset);
    try {
      await navigator.clipboard.writeText(node.textContent);
      button.replaceChildren(icon("done", 15), "Copied");
      announcement.textContent = "Copied " + what + ".";
    } catch {
      node.hidden = false;
      const range = document.createRange();
      range.selectNodeContents(node);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      button.replaceChildren("Copy manually");
      announcement.textContent = "Clipboard unavailable. The text is selected for manual copying.";
    }
    reset = setTimeout(() => button.replaceChildren(...label()), 2400);
  });
  return button;
}

function permalink(id) {
  const url = publicDirectory + "packages/" + encodeURIComponent(id) + "/";
  const fallback = link(url, url, "permalink");
  fallback.hidden = true;
  return [copyButton(fallback, "package link", true), fallback];
}

function readmeBadge(id, releaseVersion) {
  const url = publicDirectory + "packages/" + encodeURIComponent(id) + "/";
  const markup = code("[![" + id + " on RattleStack](" + url + "badge.svg)](" + url + ")");
  markup.hidden = true;
  return el("section", { class: "artifact badge" },
    div("section-title", heading("README badge"), copyButton(markup, "README badge Markdown")),
    el("img", { src: new URL("./packages/" + encodeURIComponent(id) + "/badge.svg", import.meta.url).href,
      alt: id + " version " + releaseVersion + " on RattleStack" }),
    paragraph("Copy the Markdown for a badge that links to this listing."), markup);
}

function snippet(title, text, note) {
  if (!text) return null;
  const content = code(text);
  return el("section", { class: "snippet" },
    div("section-title", heading(title), copyButton(content, title.toLowerCase())),
    note ? paragraph(note) : null,
    el("pre", {}, content));
}

function relationships(item) {
  const references = ids => el("ul", { class: "references" }, ids.map(id => {
    const dep = packages.get(id);
    if (!dep) return el("li", {}, code(id), muted("Not in this index"));
    // A removed export can still be listed from a previous release. Its
    // dependency belongs to that same release, even if a newer card exists.
    if (item.module && item.version !== dep.version && item.catalog) {
      return el("li", {}, link(item.catalog.href, [code(dep.name), version(item), muted("Pinned catalog")]));
    }
    return el("li", {}, link(packageURL(id), [code(dep.name), version(dep), icon("next", 17)]));
  }));
  const group = (title, ids) => ids.length ? [heading(title), references(ids)] : null;
  return el("section", { class: "relationships" },
    heading("Direct dependencies"),
    item.depends.length ? references(item.depends) : paragraph("None listed in this directory."),
    group("Indirect dependencies", item.indirect),
    group("Used directly by", consumers(packages, item, "depends")),
    group("Used indirectly by", consumers(packages, item, "indirect")));
}

function evidence(item) {
  const proof = item.evidence;
  return el("section", { class: "evidence" }, heading("What was checked"),
    proof ? [outside(proof.url, proof.label), paragraph(proof.scope)]
      : paragraph("No check evidence was supplied for this entry."));
}

function release(item) {
  const detail = (label, value) => value ? [el("dt", {}, label), el("dd", {}, value)] : [];
  const target = item.target?.split(/(?=\/\/|:)/).flatMap(part => [el("wbr"), part]);
  return el("section", {},
    heading("Release details"),
    el("dl", {}, detail("Author", author(item)), detail("Version", item.version),
      detail("License", item.license), detail("Type", listingKind(item)),
      detail("Selector", item.module && code(item.id + "@" + item.version)),
      detail("Module", item.module && code(item.module)), detail("Target", item.target && code(target))));
}

function artifact(item) {
  if (!item.artifact) return null;
  const hash = code(item.artifact.sha256);
  return el("section", { class: "artifact" },
    heading(item.module ? "Module archive" : "Release artifact"), outside(item.artifact.url, "Download from source"),
    div("section-title", el("h3", {}, "SHA-256"), copyButton(hash, "artifact SHA-256")),
    hash);
}

function moduleCatalog(item) {
  if (!item.catalog) return null;
  const hash = code(item.catalog.sha256);
  return el("section", { class: "artifact" },
    heading("Module catalog"),
    link(item.catalog.href, "Open catalog.json"),
    div("section-title", el("h3", {}, "SHA-256"), copyButton(hash, "catalog SHA-256")), hash);
}

function details(item) {
  const sameCommand = item.install === item.usage;
  const notes = [...new Set([item.install_note, item.usage_note].filter(Boolean))].join(" ");
  return [div("hero",
    div("wrap detail-heading", div("package-actions",
      back(lastList, lastList === "#/" ? "All packages" : "Search results"), permalink(item.id)),
      div("identity", el("h1", {}, item.name), version(item)),
      paragraph(item.summary),
      div("byline", author(item), item.release_url ? outside(item.release_url, "Upstream release") : null, tags(item)))),
    div("wrap details",
      div("instructions",
        div("links", outside(item.docs, "Documentation", "button"), outside(item.source, "Source code", "plain-button")),
        item.guides.length ? div("guides", item.guides.map(guide => outside(guide.url, guide.label))) : null,
        snippet("Install", item.install, sameCommand ? notes : item.install_note),
        sameCommand ? null : snippet("Usage", item.usage, item.usage_note), relationships(item)),
      el("aside", { "aria-label": "Package information" }, release(item), evidence(item), artifact(item), moduleCatalog(item), readmeBadge(item.id, item.version)))];
}

function guide(title, summary, ...sections) {
  return [div("hero", div("wrap detail-heading", back("#/", "All packages"), el("h1", {}, title),
    paragraph(summary))), div("wrap", div("guide", sections))];
}

function publish() {
  const version = packages?.get("rattle-init")?.version;
  const pin = version?.match(/^\d+\.\d+\.\d+$/) ? version : "0.4.0";
  const initDocs = "https://github.com/rattle-stack/tools/blob/rattle-init-v" + pin + "/init/";
  const preview = code('python3 -m pip install "rattle-init==' + pin + '"\nrattle-stack prepare rattle-package.json \\\n  --source https://github.com/OWNER/REPO \\\n  --author "Your team" --prefix packets \\\n  --license Apache-2.0 --dry-run');
  return guide("Publish a package",
    "List your library, tool or example. Readers see your name, follow your links and download directly from your release.",
    div("links", outside(proposal, "Open the listing form", "button"),
      outside(authorGuide, "Contribution guide", "plain-button")),
    heading("1. Prepare your release"),
    paragraph("Choose a version and publish your source, license, author credits and a small example. For a Rattle library, ",
      outside(initDocs + "PUBLISH.md", "the publishing guide"), " shows how to create a catalog and archive from a ",
      outside(initDocs + "examples/sample_data/rattle-package.json", "package manifest"), "."),
    div("preview snippet", paragraph("In a Python 3.11+ virtual environment, replace the repository, author, prefix and license with your own. Preview from the folder containing your manifest."),
      div("section-title", el("h3", {}, "Library preview"),
        copyButton(preview, "library preview")), el("pre", {}, preview)),
    heading("2. Test the instructions"),
    paragraph("Replace ", code("--dry-run"), " with ", code("--out ../release"), " to create your ZIP, checksum and review files. Nothing is uploaded. Attach the ZIP and checksum to your versioned release when ready."),
    paragraph("Try the install and usage commands in a clean project. Record the exact release, dependencies and any archive checksum. Link to the checks you ran and describe what they cover."),
    heading("3. Submit a listing"),
    paragraph("Use the ", outside(proposal, "guided form"), " to propose a listing for review or follow the ",
      outside(authorGuide, "contribution guide"), " to prepare a pull request. Link to the original authors, repository, documentation and versioned release. Keep existing release files available when you publish a new version."),
    paragraph("For a correction to a published entry, ", outside(registry + "/issues", "open an issue"), " with the package name, version and a link to the source."));
}

function about() {
  return guide("About RattleStack",
    "An independent community directory for developers using Rattle.",
    heading("How to use the directory"),
    paragraph("Search for a library, tool or example. Open a package to see its author, install steps and source. Choose a tag to find related work. Share the address of any package or filtered search."),
    heading("Modules and selectors"),
    paragraph("A Rattle module can export several libraries in one release. Each exported library has a listing and its own selector. Tools have separate install instructions."),
    packages?.has("core-binary") && packages.has("core-bytes")
      ? paragraph("For example, ", link("#/packages/core-binary", "binary"), " and ", link("#/packages/core-bytes", "bytes"),
        " share the ", code("rattlestack_core"), " module. Select ", code("core-binary"), " to use the binary reader and its bytes dependency.")
      : null,
    heading("How to read the evidence"),
    paragraph("Each entry describes a particular version. Follow its evidence link to see which checks ran. A packaging check alone cannot establish that a program meets its contracts."),
    paragraph("Where available, the SHA-256 identifies the exact release artifact. Inspect the source and build rules before running any commands. A matching hash alone cannot establish who created a release."),
    paragraph(outside(upstream, "Rattle"), " is a research preview from Anthropic. RattleStack is independent of Anthropic."),
    heading("Build with other developers"),
    paragraph("Share a project or ask for help in ", outside(registry + "/discussions", "GitHub Discussions"),
      ". To propose a new entry, use the ", outside(proposal, "listing form"), "."),
    heading("Use the index"),
    paragraph("You can download the ", link("./registry-snapshot.zip", "offline index"),
      " and its ", link("./registry-snapshot.zip.sha256", "checksum"),
      ". The snapshot contains JSON metadata. Before upgrading, check for more recent withdrawals online."),
    paragraph("Search runs in your browser. The ", link("./index.json", "JSON index"), " contains the same public metadata as this directory. Read the ",
      outside(registry, "registry source"), ", review the ", outside(roadmap, "project roadmap"), " or ",
      link("#/publish", "list your own package"), "."));
}

function render({ initial = false } = {}) {
  const state = routeFor(location.hash);
  const previousPage = currentPage;
  const fromList = previousPage === "list";
  const returning = state.page === "list" && previousPage === "package" && lastList === listURL(state);
  if (fromList && state.page === "package") {
    lastRow = packageURL(state.id);
    listScroll = window.scrollY;
  }
  currentPage = state.page;
  const selected = state.page === "package" ? "list" : state.page;
  for (const a of document.querySelectorAll("[data-page]")) {
    if (a.dataset.page === selected) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }

  let content;
  const item = packages?.get(state.id);
  if (state.page === "publish") content = publish();
  else if (state.page === "about") content = about();
  else if (!packages) {
    const retry = el("button", { type: "button", class: "button" }, "Retry");
    retry.addEventListener("click", load);
    content = guide("Couldn’t load packages",
      "Check your connection and retry, or inspect the index directly.",
      retry, paragraph(link("./index.json", "Open the JSON index")));
  } else if (state.page === "list") content = directory(state);
  else if (item) content = details(item);
  else content = guide("Package or page not found", "Check the address or return to the directory.",
    link("#/", "Browse packages", "button"));

  main.replaceChildren(...content);
  document.title = main.querySelector("h1").textContent + " · RattleStack";
  if (returning && lastRow) {
    const anchor = Array.from(main.querySelectorAll(".package-name")).find(a => a.hash === lastRow);
    (anchor ?? main).focus({ preventScroll: true });
    window.scrollTo(0, listScroll);
  } else if (fromList && state.page === "list" && state.kind) {
    main.querySelector(".filters [aria-current]")?.focus();
  } else if (!initial) {
    main.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }
}

async function load() {
  try {
    const response = await fetch("./index.json");
    if (!response.ok) throw new Error("Package index unavailable.");
    packages = readIndex(await response.json());
    search = searchIndex(packages);
  } catch {
    packages = undefined;
  }
  render({ initial: !currentPage });
}

document.querySelector(".skip").addEventListener("click", event => {
  event.preventDefault();
  main.focus();
});
// Shared links already contain a complete, crawlable listing. Add copy controls
// without fetching a second copy of the index or changing the canonical URL.
if (main.dataset.packageId) {
  main.querySelector(".package-actions").append(...permalink(main.dataset.packageId));
  main.querySelector("aside").append(readmeBadge(main.dataset.packageId, main.dataset.packageVersion));
  for (const section of main.querySelectorAll("[data-copy]")) {
    section.querySelector(".section-title").append(copyButton(section.querySelector("code"), section.dataset.copy));
  }
} else {
  window.addEventListener("hashchange", render);
  load();
}

window.addEventListener("keydown", event => {
  if (event.key !== "/" || event.altKey || event.ctrlKey || event.metaKey || event.isComposing
    || event.target.matches("input, textarea, select, [contenteditable]")) return;
  const input = document.querySelector("#search");
  if (input) {
    event.preventDefault();
    input.focus();
  }
});
