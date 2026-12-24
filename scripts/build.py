"""Build the searchable package directory and Bazel registry from reviewed files.

No network, build files, user commands or post-install hooks are executed here.
Run on Python 3.11+ from a checkout with a new output path.
"""
import argparse
import base64
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
from urllib.parse import urlsplit
from zipfile import ZipFile, ZipInfo

if __package__:
    from . import share
else:
    import share

ROOT = Path(__file__).resolve().parents[1]
NAME = r"[a-z](?:[a-z0-9_]{0,62}[a-z0-9])?"
MODULE = r"[a-z](?:[a-z0-9._-]{0,62}[a-z0-9])?"
PREFIX = r"[a-z](?:[a-z0-9-]{0,30}[a-z0-9])?"
VERSION = r"(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}"
HASH = r"[a-f0-9]{64}"
REPO = r"https://github\.com/([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9][A-Za-z0-9_.-]{0,99})"
CLIENT = "0.4.0"
MAX_JSON = 1024 * 1024
# Keep in step with the Rattle, AnTT and Bazel identifiers reserved by rattle-init.
RESERVED = frozenset("""
    all bazel_tools core platforms rattle std rattlestack_core
    stack_bytes stack_spans stack_math stack_linear stack_binary
    as break const continue crate else ensures enum extern false fn for ghost if
    impl in let loop match mod mut pub requires result return self struct super
    trait true type unsafe use while
    abbrev elim from record unfoldable unfolding where
""".split())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    result = {}
    for name, value in pairs:
        require(name not in result, f"Duplicate field {name!r}")
        result[name] = value
    return result


def read(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= MAX_JSON,
            f"Invalid or oversized input {path}")
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def encoded(data):
    return (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def field(value, pattern):
    require(isinstance(value, str) and re.fullmatch(pattern, value),
            f"Invalid identifier, URL or digest {str(value)[:96]!r}")
    return value


def text(value, length=260, multiline=False):
    require(isinstance(value, str) and 0 < len(value.strip()) <= length and len(value) <= length
            and all(c.isprintable() or (multiline and c == "\n") for c in value),
            "Invalid text or unprintable characters")


def link(value):
    text(value, 1024)
    parts = urlsplit(value)
    require(parts.scheme == "https" and parts.netloc == parts.hostname and value.isascii()
            and " " not in value and "\\" not in value and ".." not in parts.path.split("/")
            and re.fullmatch(r"[a-z0-9][a-z0-9.-]*\.[a-z]{2,}", parts.netloc),
            "Expected a plain HTTPS link without credentials or a custom port")


def attributed(details):
    for key in ("author", "license"):
        text(details[key], 100)
    match = re.fullmatch(REPO, field(details["source"], REPO))
    require(details["author_url"] == "https://github.com/" + match[1],
            "Credit the original repository owner")
    evidence = details["evidence"]
    require(set(evidence) == {"url", "label", "scope"}, "Include evidence URL, label and scope")
    link(evidence["url"])
    text(evidence["label"], 60)
    text(evidence["scope"], 480)


def listing(item):
    text(item["summary"])
    link(item["docs"])
    text(item["usage"], 1200, multiline=True)
    require(isinstance(item["tags"], list) and 1 <= len(item["tags"]) <= 12, "Expected 1–12 tags")
    for value in item["tags"]:
        field(value, r"[a-z0-9][a-z0-9-]{0,31}")


def clean_path(path):
    field(path, r"[a-zA-Z0-9_][a-zA-Z0-9_./+-]{0,239}")
    require(all(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.+-]*", p) and not p.endswith(".")
                for p in path.split("/")), "Unsafe member path")
    require(PurePosixPath(path).name in {"LICENSE", "NOTICE", "MODULE.bazel", "BUILD.bazel"}
            or path.endswith((".rt", ".antt")), "Only source, build files and notices may be listed")
    require(path == "MODULE.bazel" or not path.endswith("/MODULE.bazel"), "Nested module")
    for part in path.split("/"):
        require(not re.fullmatch(r"(?i)(con|aux|prn|nul|com[1-9]|lpt[1-9])(\..*)?", part),
                "Reserved device path")


def check_graph(exports):
    visited = set()
    def visit(key, pending):
        require(key in exports, f"Unknown export {key}")
        require(key not in pending, f"Cyclic dependency on {key}")
        if key in visited:
            return
        children = exports[key]["uses"]
        require(isinstance(children, list) and len(children) == len(set(children)), "Invalid uses")
        for child in children:
            visit(child, pending | {key})
        visited.add(key)
    for key in exports:
        visit(key, set())


def release(folder):
    require({f.name for f in folder.iterdir()} == {"catalog.json", "details.json", "MODULE.bazel"},
            f"Unexpected files under {folder}")
    cat = read(folder / "catalog.json")
    meta = read(folder / "details.json")
    require(set(cat) == {"schema", "module", "version", "url", "strip_prefix", "sha256",
                         "libraries", "files"}, "Unknown catalog keys")
    require(set(meta) == {"author", "author_url", "source", "license", "short", "kind",
                          "libraries", "evidence"}, "Unknown package metadata")
    module = field(cat["module"], MODULE)
    version = field(cat["version"], VERSION)
    require((module, version) == (folder.parent.name, folder.name), "Wrong package location")
    schema = "rattlestack-core/1" if module == "rattlestack_core" else "rattle-catalog/1"
    require(cat["schema"] == schema, "Unknown catalog schema")
    require(module == "rattlestack_core" or module not in RESERVED, "Reserved module name")
    require(not re.fullmatch(r"(con|aux|prn|nul|com[1-9]|lpt[1-9])(\..*)?", module),
            "Reserved device name")
    field(meta["short"], PREFIX)
    require(meta["kind"] in ("library", "example"), "Unknown kind")
    attributed(meta)
    link(cat["url"])
    asset_base = meta["source"] + "/releases/download/"
    require(cat["url"].startswith(asset_base), "Archive must come from the credited source")
    field(cat["url"][len(asset_base):], r"[A-Za-z0-9_-][A-Za-z0-9_.+-]*/[A-Za-z0-9_-][A-Za-z0-9_.+-]*\.zip")
    require(version in cat["url"].rsplit("/", 1)[-1], "Archive must include its version")
    field(cat["sha256"], HASH)
    field(cat["strip_prefix"], r"[A-Za-z0-9_-][A-Za-z0-9_.+-]{0,119}")
    files = cat["files"]
    require(isinstance(files, dict) and 2 <= len(files) <= 1024 and {"LICENSE", "MODULE.bazel"} <= files.keys(),
            "A manifest needs LICENSE and MODULE.bazel")
    require(len({key.lower() for key in files}) == len(files), "Ambiguous paths")
    for key, digest in files.items():
        clean_path(key)
        field(digest, HASH)
    modpath = folder / "MODULE.bazel"
    require(modpath.is_file() and not modpath.is_symlink() and modpath.stat().st_size < 16384, "Bad module file")
    data = modpath.read_bytes()
    require(sha256(data).hexdigest() == files["MODULE.bazel"], "Changed MODULE.bazel")
    # Start with modules whose only external dependency is Rattle itself.
    expected = (r'\s*module\(\s*name\s*=\s*"' + re.escape(module) + r'"\s*,\s*version\s*=\s*"'
                + re.escape(version) + r'"\s*,?\s*\)\s*bazel_dep\(\s*name\s*=\s*"rattle"\s*,?\s*\)\s*')
    require(re.fullmatch(expected, data.decode()), "Only literal module identity and bazel_dep on rattle are supported")
    exports = cat["libraries"]
    require(isinstance(exports, dict) and 1 <= len(exports) <= 128 and
            set(exports) == set(meta["libraries"]), "Describe each export exactly once")
    crates = set()
    for key, item in exports.items():
        field(key, NAME)
        require(len(key) <= 64, "Export name exceeds the client limit")
        require(set(item) in ({"label", "crate", "uses"}, {"label", "crate", "uses", "symbol"}),
                "Unknown export fields")
        crate = field(item["crate"], NAME)
        require(len(crate) <= 64 and (crate not in RESERVED or crate.startswith("stack_"))
                and (crate not in exports or crate == key), "Ambiguous or reserved crate")
        if "symbol" in item:
            field(item["symbol"], NAME)
            require(len(item["symbol"]) <= 64 and item["symbol"] not in RESERVED,
                    "Invalid example symbol")
        require(crate not in crates, "Duplicate crate")
        crates.add(crate)
        match = re.fullmatch(r"@" + re.escape(module) + r"//([^:]*):" + re.escape(crate), item["label"])
        require(match is not None, "Invalid Bazel target")
        prefix = match[1] + "/" if match[1] else ""
        for leaf in ("BUILD.bazel", "src/lib.rt", "proofs/Lib.antt"):
            require(prefix + leaf in files, "Missing source, build or proofs")
        desc = meta["libraries"][key]
        require(set(desc) == {"summary", "docs", "tags", "usage"}, "Unknown library fields")
        listing(desc)
    check_graph(exports)
    return cat, meta, data


def audit_blob(cat, archive):
    """Match the publisher ZIP to every recorded file without extraction."""
    require(archive.stat().st_size <= 36 * 1024**2 and not archive.is_symlink(), "Unexpected ZIP size")
    require(sha256(archive.read_bytes()).hexdigest() == cat["sha256"], "Wrong archive digest")
    files = cat["files"]
    prefix = cat["strip_prefix"] + "/"
    with ZipFile(archive) as z:
        require(len(z.infolist()) == len(files), "Unexpected number of files")
        require(sum(i.file_size for i in z.infolist()) <= 32 * 1024**2, "ZIP exceeds size limit")
        require(sorted(z.namelist()) == sorted(prefix + k for k in files), "ZIP membership mismatch")
        for entry in z.infolist():
            require(entry.file_size <= 4 * 1024**2 and entry.filename == entry.orig_filename and
                    stat.S_IFMT(entry.external_attr >> 16) in (0, stat.S_IFREG),
                    "Only regular source files are accepted")
            require(sha256(z.read(entry)).hexdigest() == files[entry.filename[len(prefix):]],
                    "Source member mismatch")


def check_history(root, base):
    """Compare to a trusted Git revision. Published catalogs and module bytes never change."""
    field(base, r"[0-9a-f]{40}")
    paths = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", "-z", base, "--", "packages"],
                                    cwd=root).decode().split("\0")
    for path in filter(bool, paths):
        if not path.endswith(("/catalog.json", "/MODULE.bazel")):
            continue
        old = subprocess.check_output(["git", "show", f"{base}:{path}"], cwd=root)
        require((root / path).is_file() and not (root / path).is_symlink()
                and old == (root / path).read_bytes(), f"Published file changed: {path}")
        if path.endswith("/catalog.json"):
            parent = str(PurePosixPath(path).parent)
            old_meta = json.loads(subprocess.check_output(["git", "show", f"{base}:{parent}/details.json"], cwd=root))
            new_meta = read(root / parent / "details.json")
            for key in ("source", "author_url", "short"):
                require(old_meta[key] == new_meta[key], f"Publisher identity changed in {parent}")


def version_key(value):
    return tuple(map(int, value.split(".")))


def indirect_exports(exports, key):
    """Only traverse this release. A later export can have a different graph."""
    direct = set(exports[key]["uses"])
    seen = set(direct)
    pending = list(direct)
    while pending:
        for child in exports[pending.pop()]["uses"]:
            if child not in seen:
                seen.add(child)
                pending.append(child)
    return sorted(seen - direct)


def tool_links(tool):
    link(tool["release_url"])
    guides = tool.get("guides", [])
    require(isinstance(guides, list) and len(guides) <= 4, "Invalid guide list")
    for guide in guides:
        require(isinstance(guide, dict) and set(guide) == {"label", "url"}, "Invalid guide fields")
        text(guide["label"], 60)
        link(guide["url"])
        require(guide["url"].startswith(tool["source"] + "/"), "Guides must be upstream")
    if tool.get("artifact") is not None:
        artifact = tool["artifact"]
        require(isinstance(artifact, dict) and set(artifact) == {"url", "sha256"}, "Invalid artifact")
        link(artifact["url"])
        field(artifact["sha256"], HASH)
        require(artifact["url"].startswith(tool["source"] + "/releases/download/") or
                (artifact["url"].startswith("https://files.pythonhosted.org/packages/") and
                 tool["release_url"].startswith("https://pypi.org/project/")),
                "Tool artifact must come from the linked project or PyPI")


def snapshot(files):
    """A reproducible, data-only snapshot for disconnected CLI users."""
    payload = BytesIO()
    with ZipFile(payload, "w") as archive:
        for path in sorted(files):
            if path != "index.json" and not path.startswith("modules/"):
                continue
            if not path.endswith(".json"):
                continue
            entry = ZipInfo("registry/" + path)
            entry.create_system = 3
            entry.external_attr = (stat.S_IFREG | 0o644) << 16
            archive.writestr(entry, files[path])
    return payload.getvalue()


def public_files(root, artifacts=None):
    packages = root / "packages"
    tools = read(root / "collections.json")
    client = next((field(tool["version"], VERSION) for tool in tools if tool["id"] == "rattle-init"
                   and tool["source"] == "https://github.com/rattle-stack/tools"), CLIENT)
    outputs = {"bazel_registry.json": b"{}\n", ".nojekyll": b""}
    modules = {}
    cards = []
    aliases = set()
    seen = set()
    withdrawn = read(root / "withdrawn.json")
    require(isinstance(withdrawn, dict), "Expected withdrawal map")
    for module_dir in sorted(packages.iterdir()):
        require(module_dir.is_dir() and not module_dir.is_symlink(), "Module must be a directory")
        module = field(module_dir.name, MODULE)
        versions, releases, yanked = {}, {}, {}
        owner = None
        for folder in sorted(module_dir.iterdir()):
            require(folder.is_dir() and not folder.is_symlink(), "Version must be a directory")
            cat, meta, data = release(folder)
            version = cat["version"]
            identity = (meta["short"], meta["source"], meta["author_url"])
            require(owner is None or owner == identity, "Unexpected publisher or alias change")
            owner = identity
            key = f"{module}@{version}"
            seen.add(key)
            if key in withdrawn:
                text(withdrawn[key], 500)
                yanked[version] = withdrawn[key]
            elif artifacts:
                audit_blob(cat, artifacts / cat["url"].split("/")[-1])
            path = f"modules/{module}/{version}/"
            catalog = (folder / "catalog.json").read_bytes()
            outputs[path + "catalog.json"] = catalog
            outputs[path + "MODULE.bazel"] = data
            outputs[path + "source.json"] = encoded({
                "integrity": "sha256-" + base64.b64encode(bytes.fromhex(cat["sha256"])).decode(),
                "strip_prefix": cat["strip_prefix"], "url": cat["url"],
            })
            versions[version] = {"catalog_sha256": sha256(catalog).hexdigest(),
                                 "exports": sorted(cat["libraries"])}
            releases[version] = (cat, meta)
        require(owner is not None and owner[0] not in aliases, "Empty or duplicate namespace")
        aliases.add(owner[0])
        ordered = sorted(versions, key=version_key)
        modules[module] = {"short": owner[0], "source": owner[1], "versions": versions, "yanked": yanked}
        outputs[f"modules/{module}/metadata.json"] = encoded({
            "homepage": owner[1], "maintainers": [{"name": meta["author"], "github": owner[2].split("/")[-1]}],
            "repository": ["github:" + owner[1].removeprefix("https://github.com/")],
            "versions": ordered, "yanked_versions": yanked,
        })
        active = [v for v in ordered if v not in yanked]
        if not active:
            continue
        # Keep a removed export discoverable at its last active version.
        # Never substitute another export when an author changes a module.
        latest = {name: version for version in active for name in releases[version][0]["libraries"]}
        for name, version in sorted(latest.items()):
            cat, meta = releases[version]
            export = cat["libraries"][name]
            alias = meta["short"]
            uid = alias + "-" + name.replace("_", "-")
            reserved = {module, *(v["crate"] for v in cat["libraries"].values())}
            demo = "demo"
            for suffix in ("", *(f"_{n}" for n in range(1, 131))):
                demo = "demo" + suffix
                if demo not in reserved:
                    break
            cards.append({
                **{k: v for k, v in meta.items() if k not in ("libraries", "short")},
                **meta["libraries"][name],
                "name": name, "id": uid, "version": cat["version"], "module": module,
                "target": export["label"], "artifact": {"sha256": cat["sha256"], "url": cat["url"]},
                "depends": [alias + "-" + n.replace("_", "-") for n in export["uses"]],
                "indirect": [alias + "-" + n.replace("_", "-")
                             for n in indirect_exports(cat["libraries"], name)],
                "install_note": "Use Python 3.11+ in a new virtual environment. This creates a project without compiling it.",
                "install": f'python3 -m pip install "rattle-init=={client}"\nrattle-stack new {demo} --with {uid}@{cat["version"]}\ncd {demo}\nrattle-stack lock --check\nrattle-stack check --dry-run',
                "usage_note": "Put imports at the top of your Rattle file and statements inside a function.",
            })
    require(set(withdrawn) <= seen, "Cannot withdraw an unknown release")
    for tool in tools:
        require(tool["kind"] == "tool" and not tool["depends"] and not tool.get("indirect"),
                "Only standalone tools belong in collections")
        listing(tool)
        attributed(tool)
        tool_links(tool)
        text(tool["install"], 1200, multiline=True)
        field(tool["id"], PREFIX)
        field(tool["name"], PREFIX)
        field(tool["version"], VERSION)
        cards.append(tool)
    require(len({p["id"] for p in cards}) == len(cards), "Duplicate package ID")
    index = encoded({"schema": "rattlestack-index/1", "packages": cards, "modules": modules})
    require(len(index) <= MAX_JSON, "Public index must fit the CLI size limit")
    outputs["index.json"] = index
    bundle = snapshot(outputs)
    outputs["registry-snapshot.zip"] = bundle
    outputs["registry-snapshot.zip.sha256"] = (
        f"{sha256(bundle).hexdigest()}  registry-snapshot.zip\n".encode("ascii")
    )
    outputs.update(share.generate(json.loads(index)))
    return outputs


def build(root, out, artifacts=None, base=None):
    if base:
        check_history(root, base)
    for parent in [root / "packages", root / "site"]:
        require(not parent.is_symlink() and not any(p.is_symlink() for p in parent.rglob("*")),
                "Symlinks are not permitted")
    outputs = public_files(root, artifacts)
    if out is not None:
        out.mkdir(parents=True, exist_ok=False)
        for name in ("index.html", "catalog.mjs", "app.js", "styles.css"):
            shutil.copyfile(root / "site" / name, out / name)
        shutil.copytree(root / "site" / "assets", out / "assets")
        for name, data in outputs.items():
            path = out / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(data)
    return outputs


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, help="new directory for the static site")
    cli.add_argument("--archives", type=Path, help="also compare every release with its local ZIP")
    cli.add_argument("--base", help="previous commit SHA whose release files must be preserved")
    args = cli.parse_args()
    result = build(ROOT, args.output, args.archives, args.base)
    idx = json.loads(result["index.json"])
    print(f"{len(idx['modules'])} modules, {len(idx['packages'])} listings, {len(result)} generated files")
