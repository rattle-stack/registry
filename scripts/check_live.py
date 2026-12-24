"""Check the published directory against reviewed bytes without running a package."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from http.client import HTTPException
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.parse import quote

if __package__:
    from .build import ROOT, build
else:
    from build import ROOT, build


BASE = "https://rattle-stack.github.io/registry/"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("The public registry should not redirect")


def check(name, expected):
    if (not name or any(part in ("", ".", "..") for part in name.split("/"))
            or "\\" in name or name.startswith("/")):
        raise ValueError("Unexpected public path")
    # Query by content hash to check the current deployment rather than an older CDN entry.
    url = BASE + quote(name, safe="/") + "?check=" + sha256(expected).hexdigest()[:16]
    request = Request(url, headers={"User-Agent": "RattleStack-registry-check"})
    with build_opener(NoRedirect).open(request, timeout=15) as response:
        if response.status != 200 or response.read(len(expected) + 1) != expected:
            raise ValueError("Unexpected status or bytes")


def verify(files, *, delays=(0, 5, 15, 30)):
    pending = {name: data for name, data in files.items() if name != ".nojekyll"}
    count = len(pending)
    if not count:
        raise ValueError("No public files to verify")
    errors = {}
    for delay in delays:
        if not pending:
            break
        if delay:
            time.sleep(delay)
        with ThreadPoolExecutor(max_workers=4) as pool:
            jobs = {name: pool.submit(check, name, data) for name, data in pending.items()}
            for name, future in jobs.items():
                try:
                    future.result()
                except (HTTPException, ValueError, OSError) as exc:
                    errors[name] = type(exc).__name__
                else:
                    pending.pop(name)
    if pending:
        summary = ", ".join(f"{name} ({errors.get(name, 'unchecked')})" for name in sorted(pending))
        raise ValueError("Public deployment differs from this checkout: " + summary)
    return count


if __name__ == "__main__":
    with TemporaryDirectory(prefix="rattlestack-site-") as tmp:
        out = Path(tmp) / "public"
        build(ROOT, out)
        files = {p.relative_to(out).as_posix(): p.read_bytes() for p in out.rglob("*") if p.is_file()}
        print(f"Verified {verify(files)} live site and registry files against this checkout.")
