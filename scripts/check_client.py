"""Smoke-test public selectors with an installed client. Never invoke a compiler."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def run(cwd, *args):
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=20)
    require(result.returncode == 0, f"{args[0]} exited with {result.returncode}: {result.stderr[:350]!r}")
    return result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    args = parser.parse_args()
    index = args.index.resolve()
    doc = json.loads(index.read_bytes())
    count = 0
    for card in doc["packages"]:
        selector = card["id"] + "@" + card["version"]
        with TemporaryDirectory() as root:
            cmd = ["rattle-stack", "--index", str(index)]
            result = json.loads(run(root, *cmd, "show", selector, "--json"))
            require(result["source"] == card["source"], "Wrong author link")
            if card["kind"] == "tool":
                continue
            require(result["sha256"] == card["artifact"]["sha256"], "Wrong archive")
            # Derive a fresh demo name from generated instructions without executing them.
            name = card["install"].splitlines()[1].split()[2]
            require(name.isidentifier(), "Invalid project name")
            run(root, *cmd, "new", name, "--with", selector)
            project = Path(root) / name
            lock = json.loads(run(project, "rattle-stack", "lock", "--check", "--json"))
            require(lock["direct"] == [card["name"]], "Wrong direct dependency")
            require(lock["closure"] == result["closure"], "Wrong dependency closure")
            checked = json.loads(run(project, *cmd, "audit", "--json"))
            require([p["status"] for p in checked["packages"]] == ["matched"], "Unmatched pin")
            preview = json.loads(run(project, "rattle-stack", "check", "--dry-run", "--json"))
            require(preview["status"] == "dry_run", "Build preview failed")
            count += 1
            print(f"{selector} · exact pin, graph, audit and build preview passed")
    print(f"Checked {count} library exports without executing their build rules.")


if __name__ == "__main__":
    main()
