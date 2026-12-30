"""Rebuild one listed release and its proofs from a clean project.

This runs the library's build files. Use a disposable machine without secrets.
It needs Bazel and RATTLE_HOME, the parent of the `rattle` module.
"""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

from build import ROOT, build, field, release, require, MODULE, VERSION


def project(module, version):
    """The files of a project whose only library is the listed one."""
    return {
        "MODULE.bazel": ('module(name = "listing_check")\n\nbazel_dep(name = "rattle")\n'
                         f'bazel_dep(name = "{module}", version = "{version}")\n'),
        "BUILD.bazel": "",
    }


def command(catalog, registry, rattle):
    labels = [item["label"] for _, item in sorted(catalog["libraries"].items())]
    return ["bazel", "--ignore_all_rc_files", "build", "--jobs=3", "--color=no", "--noshow_progress",
            f"--override_module=rattle={rattle}", f"--registry={registry.as_uri()}",
            "--registry=https://bcr.bazel.build", "--", *labels]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("module")
    parser.add_argument("version")
    args = parser.parse_args()
    folder = ROOT / "packages" / field(args.module, MODULE) / field(args.version, VERSION)
    require(folder.is_dir(), f"{args.module}@{args.version} is not listed")
    catalog, _, _ = release(folder)
    require("RATTLE_HOME" in os.environ, "Set RATTLE_HOME to the parent of the rattle module")
    rattle = Path(os.environ["RATTLE_HOME"]).resolve() / "rattle"
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary).resolve()
        # Bazel reads the generated registry, so it also enforces the listed archive digest.
        build(ROOT, root / "registry")
        consumer = root / "consumer"
        consumer.mkdir()
        for name, content in project(args.module, args.version).items():
            (consumer / name).write_text(content, encoding="utf-8")
        subprocess.run(command(catalog, root / "registry", rattle), cwd=consumer, check=True)
    print(f"Rebuilt {len(catalog['libraries'])} libraries of {args.module}@{args.version}"
          f" from the archive {catalog['sha256']}")


if __name__ == "__main__":
    main()
