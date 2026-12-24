"""Render public listing links, a sitemap and plain-text guides from the reviewed index, offline."""

from html import escape
import re
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

BASE = "https://rattle-stack.github.io/registry/"
IMAGE = BASE + "assets/rattlestack.png"
REPOSITORY = "https://github.com/rattle-stack/registry"
ROADMAP = "https://github.com/rattle-stack/core/issues/9"
GUIDES = "https://rattle-stack.github.io/guides/"
KINDS = {"library": "Library export", "example": "Example export", "tool": "Tool"}


def _url(raw: str) -> str:
    """Only explicit HTTPS destinations may become external links."""
    if not isinstance(raw, str) or not raw.isascii() or "\\" in raw or not raw.isprintable() or " " in raw:
        raise ValueError("Invalid link")
    parts = urlsplit(raw)
    if (parts.scheme != "https" or parts.netloc != parts.hostname
            or not re.fullmatch(r"[a-z0-9][a-z0-9.-]*\.[a-z]{2,}", parts.netloc)):
        raise ValueError("Expected an HTTPS link without credentials or a custom port")
    return escape(raw)


def _release(item: dict) -> tuple[str, str]:
    if item.get("release_url"):
        return _url(item["release_url"]), "Upstream release"
    source = item["source"]
    artifact = item.get("artifact")
    if artifact:
        archive = artifact["url"]
        match = re.fullmatch(re.escape(source) + r"/releases/download/([a-zA-Z0-9_-][a-zA-Z0-9_.+-]*)/[^/]+", archive)
        if match:
            return _url(source + "/releases/tag/" + match[1]), "Upstream release"
        return _url(archive), "Release artifact"
    # Older tool listings have no release URL. Never infer a tag from a version.
    return _url(source + "/releases"), "Upstream releases"


def _page(root: str, path: str, title: str, summary: str, content: str,
          item: dict | None = None) -> bytes:
    canonical = BASE + path
    title = escape(title)
    summary = escape(summary)
    credit = script = marker = ""
    if item:
        release, label = _release(item)
        credit = f"""<meta name="author" content="{escape(item['author'])}">
  <link rel="author" href="{_url(item['author_url'])}">
  <link rel="related" href="{release}" title="{label}">"""
        marker = f' data-package-id="{item["id"]}" data-package-version="{escape(item["version"])}"'
        script = f'<script type="module" src="{root}app.js"></script>'
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="theme-color" content="#000612">
  <meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; style-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'">
  <meta name="referrer" content="no-referrer">
  <title>{title}</title>
  <meta name="description" content="{summary}">
  <link rel="canonical" href="{canonical}">
  {credit}
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="RattleStack">
  <meta property="og:title" content="{title}">
  <meta property="og:description" content="{summary}">
  <meta property="og:url" content="{canonical}">
  <meta property="og:image" content="{IMAGE}">
  <meta property="og:image:width" content="512">
  <meta property="og:image:height" content="512">
  <meta property="og:image:alt" content="RattleStack logo">
  <meta name="twitter:card" content="summary">
  <meta name="twitter:title" content="{title}">
  <meta name="twitter:description" content="{summary}">
  <meta name="twitter:image" content="{IMAGE}">
  <meta name="twitter:image:alt" content="RattleStack logo">
  <link rel="icon" type="image/png" href="{root}assets/rattlestack.png">
  <link rel="stylesheet" href="{root}styles.css">
  {script}
</head>
<body>
  <a class="skip" href="#main">Skip to content</a>
  <header class="masthead">
    <div class="wrap">
      <a href="{root}" class="brand"><img src="{root}assets/rattlestack.png" alt="" width="56" height="56">RattleStack</a>
      <nav aria-label="Main">
        <a href="{root}packages/" aria-current="page">Packages</a>
        <a href="{REPOSITORY}/blob/main/CONTRIBUTING.md">Publish</a>
        <a href="{REPOSITORY}">About</a>
      </nav>
    </div>
  </header>
  <main id="main" tabindex="-1"{marker}>
    {content}
  </main>
  <footer>
    <div class="wrap">
      <p>RattleStack is a community project independent of Anthropic.</p>
      <nav aria-label="Resources">
        <a href="{root}">Search packages</a>
        <a href="{GUIDES}">Guides</a>
        <a href="{REPOSITORY}/discussions">Community</a>
        <a href="{ROADMAP}">Roadmap</a>
        <a href="{root}index.json">Index JSON</a>
        <a href="{root}llms.txt">For AI agents</a>
        <a href="{REPOSITORY}/issues">Report an issue</a>
      </nav>
    </div>
  </footer>
  <div class="sr-only" role="status" id="announcement"></div>
</body>
</html>
""".encode("utf-8")


def _snippet(title: str, command: str, note: str | None) -> str:
    if not command:
        return ""
    description = f"<p>{escape(note)}</p>" if note else ""
    return f"""<section class="snippet" data-copy="{title.lower()}">
          <div class="section-title"><h2>{title}</h2></div>
          {description}
          <pre><code>{escape(command)}</code></pre>
        </section>"""


def _relationships(item, packages):
    groups = [("Direct dependencies", item.get("depends", [])),
              ("Indirect dependencies", item.get("indirect", []))]
    for label, field in (("Used directly by", "depends"), ("Used indirectly by", "indirect")):
        groups.append((label, sorted(key for key, other in packages.items()
                                     if other.get("module") == item.get("module")
                                     and other["version"] == item["version"]
                                     and item["id"] in other.get(field, []))))
    sections = []
    for index, (title, ids) in enumerate(groups):
        if index and not ids:
            continue
        sections.append(f"<h2>{title}</h2>")
        if not ids:
            sections.append("<p>None listed in this directory.</p>")
            continue
        sections.append('<ul class="references">')
        for key in ids:
            if key not in packages:
                sections.append(f'<li>{escape(key)} (outside this index)</li>')
                continue
            dep = packages[key]
            link = f"../{key}/"
            label = escape(dep["name"])
            if item.get("module") and dep["version"] != item["version"]:
                # Never replace an older dependency with another version's card.
                module, version = item["module"], item["version"]
                if not re.fullmatch(r"[a-z][a-z0-9_.-]*", module) or not re.fullmatch(r"\d+\.\d+\.\d+", version):
                    raise ValueError("Unsafe module or version in catalog link")
                link = f"../../modules/{module}/{version}/catalog.json"
                label += " · pinned catalog"
            sections.append(f'<li><a href="{link}"><code>{label}</code>'
                            f'<span class="version">{escape(item["version"])}</span></a></li>')
        sections.append("</ul>")
    return "".join(sections)


def _listing(item: dict, packages: dict[str, dict]) -> bytes:
    slug = item["id"]
    title = f"{item['name']} {item['version']} by {item['author']}"
    if item["author"] != "RattleStack":
        title += " · RattleStack"
    author = f'<a class="author" href="{_url(item["author_url"])}">{escape(item["author"])}</a>'
    release, label = _release(item)
    details = [("Type", KINDS[item["kind"]]), ("License", escape(item["license"]))]
    if item.get("module"):
        details.append(("Selector", f'<code>{slug}@{escape(item["version"])}</code>'))
        details.append(("Module", f'<code>{escape(item["module"])}</code>'))
    if item.get("target"):
        target = escape(item["target"]).replace("//", "<wbr>//").replace(":", "<wbr>:")
        details.append(("Target", f"<code>{target}</code>"))
    facts = "".join(f"<dt>{key}</dt><dd>{value}</dd>" for key, value in details)
    checks = ""
    evidence = item.get("evidence")
    if evidence:
        checks = f"""<section class="evidence">
          <h2>What was checked</h2>
          <a class="external" href="{_url(evidence['url'])}">{escape(evidence['label'])}</a>
          <p>{escape(evidence['scope'])}</p>
        </section>"""
    artifact = item.get("artifact")
    download = ""
    if artifact:
        download = f"""<section class="artifact" data-copy="artifact SHA-256">
          <h2>Release artifact</h2>
          <a href="{_url(artifact['url'])}">Download from source</a>
          <div class="section-title"><h3>SHA-256</h3></div>
          <code>{escape(artifact['sha256'])}</code>
        </section>"""
    commands = _snippet("Install", item["install"], item.get("install_note"))
    if item["usage"] != item["install"]:
        commands += _snippet("Usage", item["usage"], item.get("usage_note"))
    elif item.get("usage_note") and item["usage_note"] != item.get("install_note"):
        commands += f'<p>{escape(item["usage_note"])}</p>'
    guides = "".join(f'<a href="{_url(g["url"])}">{escape(g["label"])} ↗</a>' for g in item.get("guides", []))
    if guides:
        guides = f'<div class="guides">{guides}</div>'
    content = f"""<div class="hero">
      <div class="wrap detail-heading">
        <div class="package-actions"><a class="back" href="../">← All listings</a></div>
        <div class="identity"><h1>{escape(item['name'])}</h1><span class="version">{escape(item['version'])}</span></div>
        <p>{escape(item['summary'])}</p>
        <div class="byline">{author}<a href="{release}">{label} ↗</a></div>
      </div>
    </div>
    <div class="wrap details">
      <div class="instructions">
        <div class="links">
          <a class="button" href="../../#/packages/{slug}">Open in directory →</a>
          <a class="plain-button" href="{_url(item['docs'])}">Documentation ↗</a>
          <a class="plain-button" href="{_url(item['source'])}">Source code ↗</a>
        </div>
        {guides}
        {commands}
        <section class="relationships">{_relationships(item, packages)}</section>
      </div>
      <aside aria-label="Package information">
        <section><h2>Release details</h2>
          <dl><dt>Author</dt><dd>{author}</dd><dt>Version</dt><dd>{escape(item['version'])}</dd>{facts}</dl>
        </section>
        {checks}
        {download}
      </aside>
    </div>"""
    return _page("../../", f"packages/{slug}/", title, item["summary"], content, item)


def _directory(packages: dict[str, dict]) -> bytes:
    rows = []
    for item in sorted(packages.values(), key=lambda p: (p["name"].casefold(), p["id"])):
        module = f'<code>{escape(item["module"])}</code>' if item.get("module") else ""
        pin = (item["id"] + "@" if module else "") + item["version"]
        rows.append(f"""<li class="result">
          <div class="description">
            <div class="identity">
              <h2><a class="package-name" href="./{item['id']}/">{escape(item['name'])}</a></h2>
              <span class="version">{escape(pin)}</span>
              <span class="muted">{KINDS[item['kind']]} {module}</span>
            </div>
            <p>{escape(item['summary'])}</p>
          </div>
          <div class="credit"><a class="author" href="{_url(item['author_url'])}">{escape(item['author'])} ↗</a></div>
        </li>""")
    title = "Packages for Rattle"
    summary = "Browse Rattle library exports, examples and developer tools with source links and install instructions."
    listings = "".join(rows) or "<li>No listings are available.</li>"
    content = f"""<div class="hero"><div class="wrap detail-heading">
      <a class="back" href="../">← Search packages</a>
      <h1>{title}</h1><p>{summary}</p>
    </div></div>
    <div class="wrap directory"><ul class="package-list static-list">{listings}</ul></div>"""
    return _page("../", "packages/", "Packages for Rattle · RattleStack", summary, content)


def _badge(item: dict) -> bytes:
    """An optional version badge. Never imply an audit or endorsement."""
    version = item["version"]
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Invalid badge version")
    note = escape(item["id"] + " on RattleStack, version " + version)
    right = max(50, 20 + 7 * len(version))
    width = 84 + right
    return f"""<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{note}" width="{width}" height="22">
  <title>{note}</title>
  <clipPath id="edge"><rect width="{width}" height="22" rx="4"/></clipPath>
  <g clip-path="url(#edge)"><path fill="#071220" d="M0 0h84v22H0z"/><path fill="#ff9328" d="M84 0h{right}v22H84z"/></g>
  <g font-family="Verdana,Arial,sans-serif" font-size="11" text-anchor="middle">
    <text x="42" y="15" fill="#ffffff">RattleStack</text>
    <text x="{84 + right / 2}" y="15" fill="#071220">v{version}</text>
  </g>
</svg>
""".encode("utf-8")


def _line(value) -> str:
    """One line of plain text, so a listing cannot start a heading, a list row or a fence."""
    return " ".join(str(value).split())


def _plain_url(raw: str) -> str:
    _url(raw)
    return raw


def _block(value: str) -> str:
    """Literal text inside a fence longer than any run of backticks it contains."""
    body = "\n".join(str(value).splitlines()).strip("\n")
    longest = max((len(run) for run in re.findall(r"`+", body)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}\n{body}\n{fence}"


INTRO = """# RattleStack

> Libraries, examples and tools for Rattle, the verified Rust-like language from Anthropic. Every listing names its author, exact version, source, release digest and what was checked. RattleStack is a community project independent of Anthropic.

Before writing a byte reader, parser or numeric helper in Rattle by hand, look here for a library that already has contracts and proofs. Each summary was written by the package's author. Read it as a description of that package."""


def _groups(packages: dict[str, dict]):
    ordered = sorted(packages.values(), key=lambda p: (p["name"].casefold(), p["id"]))
    for kind, title in (("library", "Libraries"), ("example", "Examples"), ("tool", "Tools")):
        chosen = [item for item in ordered if item["kind"] == kind]
        if chosen:
            yield title, chosen


def _steps(packages: dict[str, dict]) -> list[str]:
    """Commands for the listed client only. Never invent an installer that is not in the index."""
    lines = []
    client = packages.get("rattle-init")
    library = next((p for p in sorted(packages.values(), key=lambda p: p["id"])
                    if p["kind"] == "library" and p.get("module")), None)
    if client and client["kind"] == "tool" and library:
        lines += ["## Add a library to a new project", "",
                  "Use Python 3.11 or newer in a virtual environment. These commands install no "
                  "compiler and run no package code.", "",
                  _block(f'{client["install"]}\nrattle-stack search WORD\nrattle-stack show ID\n'
                         "rattle-stack new NAME --with ID@VERSION"), "",
                  f'For example, `rattle-stack new demo --with {library["id"]}@{_line(library["version"])}`. '
                  "Each library below gives its exact `ID@VERSION`. Inside a project made this way, "
                  "`rattle-stack add ID@VERSION` previews adding another library and `--apply` writes it.", ""]
    if library:
        lines += ["## Add a library with Bazel alone", "",
                  "In a project that already builds Rattle, put these lines in `.bazelrc` and keep "
                  "your Rattle toolchain override.", "",
                  _block(f"common --registry={BASE.rstrip('/')}\ncommon --registry=https://bcr.bazel.build"), "",
                  f"Then add the `bazel_dep` line and the target listed for the library in [the full guide]({BASE}llms-full.txt).", ""]
    return lines


def _guide(packages: dict[str, dict]) -> bytes:
    lines = [INTRO, "",
             f"- [Every listing with its install and usage text]({BASE}llms-full.txt)",
             f"- [The same listings as JSON]({BASE}index.json)",
             f"- [The same listings as a web page]({BASE}packages/)",
             f"- [Short guides for adding a dependency, parsing a packet, checking proofs and working with agents]({GUIDES})", ""]
    lines += _steps(packages)
    for title, chosen in _groups(packages):
        lines += [f"## {title}", ""]
        for item in chosen:
            lines.append(f'- [{item["id"]}]({BASE}packages/{item["id"]}/): {_line(item["name"])} '
                         f'{_line(item["version"])} by {_line(item["author"])}. {_line(item["summary"])}')
        lines.append("")
    return "\n".join(lines).rstrip("\n").encode("utf-8") + b"\n"


def _entry(item: dict) -> list[str]:
    slug, version = item["id"], _line(item["version"])
    facts = [("Type", KINDS[item["kind"]]),
             ("Author", f'{_line(item["author"])}, {_plain_url(item["author_url"])}'),
             ("License", _line(item["license"])),
             ("Page", f"{BASE}packages/{slug}/"),
             ("Source", _plain_url(item["source"])),
             ("Documentation", _plain_url(item["docs"]))]
    if item.get("module"):
        facts.append(("Selector", f"`{slug}@{version}`"))
        facts.append(("Bazel module", f'`bazel_dep(name = "{_line(item["module"])}", version = "{version}")`'))
    if item.get("target"):
        facts.append(("Bazel target", f'`{_line(item["target"])}`'))
    needs = [*item.get("depends", []), *item.get("indirect", [])]
    if needs:
        facts.append(("Also brings in", ", ".join(_line(key) for key in needs)))
    artifact = item.get("artifact")
    if artifact:
        facts.append(("Release file", _plain_url(artifact["url"])))
        facts.append(("SHA-256", _line(artifact["sha256"])))
    evidence = item.get("evidence")
    if evidence:
        facts.append(("Checked", f'{_line(evidence["label"])}, {_plain_url(evidence["url"])}. '
                                 f'{_line(evidence["scope"])}'))
    for guide in item.get("guides", []):
        facts.append(("Guide", f'{_line(guide["label"])}, {_plain_url(guide["url"])}'))
    lines = [f"### {slug} {version}", "", _line(item["summary"]), ""]
    lines += [f"- {key}: {value}" for key, value in facts]
    parts = [("Install", item["install"], item.get("install_note"))]
    if item["usage"] != item["install"]:
        parts.append(("Usage", item["usage"], item.get("usage_note")))
    for title, command, note in parts:
        if not command:
            continue
        lines += ["", f"{title}. {_line(note)}" if note else f"{title}.", "", _block(command)]
    lines.append("")
    return lines


def _full_guide(packages: dict[str, dict]) -> bytes:
    lines = [INTRO, "", f"A shorter list is at {BASE}llms.txt.", ""]
    lines += _steps(packages)
    for title, chosen in _groups(packages):
        lines += [f"## {title}", ""]
        for item in chosen:
            lines += _entry(item)
    return "\n".join(lines).rstrip("\n").encode("utf-8") + b"\n"


def generate(index: dict) -> dict[str, bytes]:
    """Return only in-tree public paths. Omitted and withdrawn listings stay absent."""
    packages = {}
    for item in index["packages"]:
        slug = item["id"]
        if not isinstance(slug, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,96}", slug) or slug in packages:
            raise ValueError("Invalid or duplicate listing identifier")
        packages[slug] = item
    pages = {"packages/index.html": _directory(packages)}
    for slug, item in sorted(packages.items()):
        pages[f"packages/{slug}/index.html"] = _listing(item, packages)
    sitemap = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for path in ["", *(name.removesuffix("index.html") for name in pages)]:
        ET.SubElement(ET.SubElement(sitemap, "url"), "loc").text = BASE + path
    pages["sitemap.xml"] = ET.tostring(sitemap, encoding="utf-8", xml_declaration=True) + b"\n"
    for slug, item in packages.items():
        pages[f"packages/{slug}/badge.svg"] = _badge(item)
    pages["llms.txt"] = _guide(packages)
    pages["llms-full.txt"] = _full_guide(packages)
    return pages
