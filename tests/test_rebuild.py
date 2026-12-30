"""Check what a rebuild asks Bazel to do, without running it."""
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import rebuild  # noqa: E402
from build import release  # noqa: E402


class RebuildTests(unittest.TestCase):
    def test_every_listed_library_is_built_from_the_generated_registry(self):
        for folder in sorted((ROOT / "packages").glob("*/*")):
            catalog, _, _ = release(folder)
            command = rebuild.command(catalog, Path("/r"), Path("/rattle"))
            labels = command[command.index("--") + 1:]
            self.assertEqual(sorted(labels), sorted(v["label"] for v in catalog["libraries"].values()))
            self.assertIn("--registry=file:///r", command)

    def test_project_depends_on_the_exact_version(self):
        files = rebuild.project("sample_data", "1.0.0")
        self.assertRegex(files["MODULE.bazel"], re.escape('bazel_dep(name = "sample_data", version = "1.0.0")'))


if __name__ == "__main__":
    unittest.main()
