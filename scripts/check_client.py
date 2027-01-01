"""Smoke-test public selectors with an installed client. Never invoke a compiler."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


# The starters that also call a library on which their own one is not built: the one for p256dh makes its keys with hkdf.
STARTER_ALSO = {("rattlestack_core", "p256dh"): {"hkdf"}}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def run(cwd, *args):
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=20)
    require(result.returncode == 0, f"{args[0]} exited with {result.returncode}: {result.stderr[:350]!r}")
    return result.stdout


def release_cases(doc):
    """Exercise every advertised pin, including earlier versions of a current export."""
    cards = {row["id"]: row for row in doc["packages"]}
    for row in doc["packages"]:
        if row["kind"] == "tool":
            yield row, row["version"]
    for module, item in sorted(doc["modules"].items()):
        for version, release in sorted(item["versions"].items()):
            if version in item["yanked"]:
                continue
            for name in release["exports"]:
                uid = item["short"] + "-" + name.replace("_", "-")
                row = cards[uid]
                require(row["module"] == module and row["name"] == name, "Unstable listing identity")
                yield row, version


def pinned_closure(index, doc, card, version, also=()):
    module = card["module"]
    record = doc["modules"][module]["versions"][version]
    contents = (index.parent / "modules" / module / version / "catalog.json").read_bytes()
    require(sha256(contents).hexdigest() == record["catalog_sha256"], "Catalog digest drift")
    catalog = json.loads(contents)
    closure, pending = set(), [card["name"], *also]
    while pending:
        name = pending.pop()
        if name not in closure:
            closure.add(name)
            pending.extend(catalog["libraries"][name]["uses"])
    return catalog["sha256"], sorted(closure)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    args = parser.parse_args()
    index = args.index.resolve()
    doc = json.loads(index.read_bytes())
    count = 0
    for card, version in release_cases(doc):
        selector = card["id"] + "@" + version
        with TemporaryDirectory() as root:
            cmd = ["rattle-stack", "--index", str(index)]
            result = json.loads(run(root, *cmd, "show", selector, "--json"))
            require(result["source"] == card["source"], "Wrong author link")
            if card["kind"] == "tool":
                continue
            digest, closure = pinned_closure(index, doc, card, version)
            require(result["sha256"] == digest and result["version"] == version, "Wrong release")
            if version == card["version"]:
                require(digest == card["artifact"]["sha256"], "Wrong archive on package page")
            # Derive a fresh demo name from generated instructions without executing them.
            name = card["install"].splitlines()[1].split()[2]
            require(name.isidentifier(), "Invalid project name")
            run(root, *cmd, "new", name, "--with", selector)
            project = Path(root) / name
            lock = json.loads(run(project, "rattle-stack", "lock", "--check", "--json"))
            # A starter may also call what its library is built on: the one for enroll signs in with passkey.
            direct = set(lock["direct"])
            also = direct & STARTER_ALSO.get((card["module"], card["name"]), set())
            require(card["name"] in direct and direct <= {*closure, *also}, f"{selector}: wrong direct dependencies {sorted(direct)}")
            require(result["closure"] == closure, "Wrong dependency closure")
            require(lock["closure"] == pinned_closure(index, doc, card, version, also)[1], "Wrong dependency closure in the lock")
            require(lock["version"] == version and lock["sha256"] == digest, "Incorrect lock pin")
            checked = json.loads(run(project, *cmd, "audit", "--json"))
            require([p["status"] for p in checked["packages"]] == ["matched"], "Unmatched pin")
            preview = json.loads(run(project, "rattle-stack", "check", "--dry-run", "--json"))
            require(preview["status"] == "dry_run", "Build preview failed")
            count += 1
            print(f"{selector} · exact pin, graph, audit and build preview passed")
    print(f"Checked {count} active export and version combinations without executing build rules.")


if __name__ == "__main__":
    main()
