#!/usr/bin/env bash
# Use only RattleStack's own two pinned, reviewed libraries.
set -euo pipefail
cd "$(dirname "$0")"
: "${RATTLE_HOME:?Set RATTLE_HOME to the parent of the rattle module.}"
base="https://rattle-stack.github.io/registry"
flags=("--override_module=rattle=$RATTLE_HOME/rattle" "--registry=$base" "--registry=https://bcr.bazel.build" --color=no --noshow_progress)
bazel=(bazel --ignore_all_rc_files)
"${bazel[@]}" build --jobs=3 "${flags[@]}" //:packet_comparison
python3 -B - "$base" <<'PY'
import hashlib, json, sys
from pathlib import Path
hashes = json.loads(Path("MODULE.bazel.lock").read_bytes())["registryFileHashes"]
for name, version in [("rattlestack_core", "0.2.0"), ("sample_data", "1.0.0")]:
    url = f"{sys.argv[1]}/modules/{name}/{version}/"
    for file in ("MODULE.bazel", "source.json"):
        published = Path("../../public/modules") / name / version / file
        expected = hashlib.sha256(published.read_bytes()).hexdigest()
        if hashes.get(url + file) != expected:
            raise SystemExit(f"Unexpected live {name} {file} digest")
    print(f"Live {name}@{version} matches the reviewed release")
PY
before=$(sha256sum MODULE.bazel.lock)
"${bazel[@]}" build --jobs=3 "${flags[@]}" --lockfile_mode=error //:packet_comparison
test "$before" = "$(sha256sum MODULE.bazel.lock)"
status=0
output=$("${bazel[@]}" run --jobs=1 "${flags[@]}" //wrong:wrong.dev 2>&1) || status=$?
if ! grep -Fq 'error: `reversed` has goals' <<<"$output" ||
   ! grep -Eq '^ *goal returns-clause-agree,' <<<"$output" ||
   [[ $(grep -c '^ *goal ' <<<"$output") -ne 1 ]]; then
    printf '%s\n' "$output" >&2
    echo "Missing the expected disagreement diagnostic, exit $status." >&2
    exit 1
fi
echo "The independent decoders agree and the swapped-byte implementation fails as expected."
