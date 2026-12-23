"""Validate the listed upstream ZIP files as data. No install, build or extraction."""
from pathlib import Path
import argparse
import tempfile
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from build import ROOT, audit_blob, read, release, require


class ReleaseRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        candidate = urlsplit(newurl)
        require(candidate.scheme == "https" and candidate.netloc in
                {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"},
                "Unexpected release redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--module", help="check only this module")
    parser.add_argument("--root", type=Path, default=ROOT, help="registry input tree")
    args = parser.parse_args()
    count = 0
    client = build_opener(ReleaseRedirects)
    withdrawn = read(args.root / "withdrawn.json")
    for entry in sorted((args.root / "packages").glob("*/*")):
        if args.module and entry.parent.name != args.module:
            continue
        cat, _, _ = release(entry)
        count += 1
        if f"{cat['module']}@{cat['version']}" in withdrawn:
            print("Skipping withdrawn release", cat["module"], cat["version"])
            continue
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "archive.zip"
            with client.open(Request(cat["url"], headers={"User-Agent": "RattleStack-Registry"}), timeout=40) as stream:
                require(stream.status == 200, "Expected a published release file")
                size = 0
                with path.open("xb") as output:
                    while block := stream.read(65536):
                        size += len(block)
                        require(size <= 36 * 1024**2, "Oversized release")
                        output.write(block)
            audit_blob(cat, path)
        print(f"{cat['module']}@{cat['version']}: {len(cat['files'])} published files matched")
    require(count > 0, "No matching packages")


if __name__ == "__main__":
    main()
