"""Registry invariants. All fixtures are local; no compiler, release download or credentials."""
import base64
import io
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from scripts.build import ROOT, audit_blob, build, check_history, indirect_exports, public_files, read


class RegistryTests(unittest.TestCase):
    def test_indirect_graph_deduplicates_paths_and_omits_direct_targets(self):
        edges = {"a": ["b", "c"], "b": ["c", "d"], "c": ["d"], "d": ["e"], "e": []}
        graph = {name: {"uses": children} for name, children in edges.items()}
        self.assertEqual(indirect_exports(graph, "a"), ["d", "e"])
        self.assertEqual(indirect_exports(graph, "b"), ["e"])
        self.assertEqual(indirect_exports(graph, "d"), [])

    def test_active_cards_use_the_reviewed_installer_version(self):
        index = json.loads(public_files(ROOT)["index.json"])
        installer, = (item for item in index["packages"] if item["id"] == "rattle-init")
        pin = f"rattle-init=={installer['version']}"
        requirements = (ROOT / "client-requirements.txt").read_text(encoding="utf-8")
        self.assertIn(pin + " --hash=sha256:", requirements)
        if installer.get("artifact"):
            self.assertIn(pin + " --hash=sha256:" + installer["artifact"]["sha256"], requirements)
        for row in index["packages"]:
            if row.get("module"):
                self.assertIn(pin, row["install"])
                self.assertIn(f"--with {row['id']}@{row['version']}", row["install"])

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.entry = self.root / "packages" / "sample_data" / "1.0.0"
        shutil.copytree(ROOT / "packages" / "sample_data" / "1.0.0", self.entry)
        (self.root / "collections.json").write_text("[]")
        (self.root / "withdrawn.json").write_text("{}")

    def edit(self, filename, fn):
        path = self.entry / filename
        obj = read(path)
        fn(obj)
        path.write_text(json.dumps(obj))

    def test_site_is_reproducible_and_only_ships_expected_assets(self):
        out = self.root / "built"
        a = build(ROOT, out)
        self.assertEqual(a, public_files(ROOT))
        self.assertFalse((out / "_tests").exists())
        self.assertFalse((out / "scripts").exists())
        for path, contents in a.items():
            self.assertEqual((out / path).read_bytes(), contents)
        with self.assertRaises(FileExistsError):
            build(ROOT, out)

    def test_bazel_and_cli_have_one_origin(self):
        data = public_files(self.root)
        base = "modules/sample_data/1.0.0/"
        catalog = json.loads(data[base + "catalog.json"])
        source = json.loads(data[base + "source.json"])
        self.assertEqual(source["url"], catalog["url"])
        self.assertEqual(source["integrity"], "sha256-" + base64.b64encode(bytes.fromhex(catalog["sha256"])).decode())
        index = json.loads(data["index.json"])
        self.assertEqual(index["modules"]["sample_data"]["versions"]["1.0.0"]["catalog_sha256"],
                         sha256(data[base + "catalog.json"]).hexdigest())
        self.assertEqual(len(index["packages"]), 2)
        self.assertTrue(all(r["artifact"]["url"].startswith(r["source"] + "/releases/download/")
                            for r in index["packages"]))

    def test_offline_snapshot_is_identical_and_contains_only_json(self):
        data = public_files(ROOT)
        archive = data["registry-snapshot.zip"]
        self.assertEqual(data["registry-snapshot.zip.sha256"].decode(),
                         sha256(archive).hexdigest() + "  registry-snapshot.zip\n")
        with ZipFile(io.BytesIO(archive)) as z:
            files = {k for k in data if k.endswith(".json") and (k == "index.json" or k.startswith("modules/"))}
            self.assertEqual(z.namelist(), sorted("registry/" + k for k in files))
            for key in files:
                self.assertEqual(data[key], z.read("registry/" + key))

    def test_withdrawal_retains_bytes_but_stops_discovery(self):
        before = public_files(self.root)
        (self.root / "withdrawn.json").write_text('{"sample_data@1.0.0":"Inconsistent declaration"}')
        after = public_files(self.root)
        self.assertEqual(json.loads(after["index.json"])["packages"], [])
        for key in before:
            if "/1.0.0/" in key:
                self.assertEqual(before[key], after[key])
        self.assertEqual(json.loads(after["modules/sample_data/metadata.json"])["yanked_versions"],
                         {"1.0.0": "Inconsistent declaration"})

    def test_unknown_withdrawal_is_an_error(self):
        (self.root / "withdrawn.json").write_text('{"sample_data@1.0.1":"Never published"}')
        with self.assertRaisesRegex(ValueError, "unknown"):
            public_files(self.root)

    def test_withdrawn_broken_link_does_not_block_deployment(self):
        (self.root / "withdrawn.json").write_text('{"sample_data@1.0.0":"Release removed"}')
        public_files(self.root, artifacts=self.root / "does-not-exist")

    def test_export_removed_in_newer_version_stays_pinned_to_its_last_release(self):
        new = self.entry.parent / "2.0.0"
        new.mkdir()
        for item in self.entry.iterdir():
            (new / item.name).write_bytes(item.read_bytes().replace(b"1.0.0", b"2.0.0"))
        self.entry = new
        self.edit("catalog.json", lambda doc: doc["files"].update(
            {"MODULE.bazel": sha256((new / "MODULE.bazel").read_bytes()).hexdigest()}))
        for filename in ("catalog.json", "details.json"):
            self.edit(filename, lambda doc: doc["libraries"].pop("text"))
        index = json.loads(public_files(self.root)["index.json"])
        versions = {item["id"]: item["version"] for item in index["packages"]}
        self.assertEqual(versions, {"sample-wire": "2.0.0", "sample-text": "1.0.0"})

    def test_registry_rejects_changed_module_even_with_a_new_digest(self):
        path = self.entry / "MODULE.bazel"
        data = path.read_bytes() + b"register_toolchains(\"//:extra\")\n"
        path.write_bytes(data)
        self.edit("catalog.json", lambda d: d["files"].update({"MODULE.bazel": sha256(data).hexdigest()}))
        with self.assertRaisesRegex(ValueError, "literal"):
            public_files(self.root)

    def test_prevent_symlinked_entries(self):
        path = self.entry / "MODULE.bazel"
        target = self.root / "saved-module"
        path.rename(target)
        try:
            path.symlink_to(target)
        except OSError:
            self.skipTest("Symlinks not enabled")
        with self.assertRaises(ValueError):
            public_files(self.root)

    def test_archive_mismatch_stops_verification(self):
        p = self.root / "wrong.zip"
        catalog = read(self.entry / "catalog.json")
        with ZipFile(p, "w") as z:
            z.writestr("../injected.rt", b"")
        with self.assertRaisesRegex(ValueError, "Wrong archive digest"):
            audit_blob(catalog, p)
        catalog["sha256"] = sha256(p.read_bytes()).hexdigest()
        with self.assertRaisesRegex(ValueError, "Unexpected number"):
            audit_blob(catalog, p)

    def test_immutable_inputs_even_if_metadata_changes(self):
        def git(*args):
            return subprocess.check_output(["git", "-C", str(self.root), *args], text=True).strip()
        git("init", "--quiet")
        git("add", "packages")
        git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
            "-c", "commit.gpgsign=false", "commit", "-qm", "Fixture")
        sha = git("rev-parse", "HEAD")
        check_history(self.root, sha)
        self.edit("details.json", lambda d: d["libraries"]["wire"].update(summary="Clarified purpose"))
        check_history(self.root, sha)
        self.edit("details.json", lambda d: d.update(short="impostor"))
        with self.assertRaisesRegex(ValueError, "Publisher identity"):
            check_history(self.root, sha)
        self.edit("catalog.json", lambda d: d.update(sha256="2" * 64))
        with self.assertRaisesRegex(ValueError, "Published file changed"):
            check_history(self.root, sha)

    def test_bad_catalogs(self):
        path = self.entry / "catalog.json"
        original = path.read_bytes()
        for kind, change in (
            ("cycle", lambda c: c["libraries"]["text"].update(uses=["text"])),
            ("reserved", lambda c: c["libraries"]["text"].update(symbol="return")),
            ("cross-module", lambda c: c["libraries"]["wire"].update(label="@other//:packet_reader")),
            ("unknown", lambda c: c["libraries"]["wire"].update(uses=["maybe"])),
            ("credential", lambda c: c.update(url="https://user@github.com/owner/repo/releases/download/v1.0.0/t-1.0.0.zip")),
            ("origin", lambda c: c.update(url="https://github.com/other/owner/releases/download/v1.0.0/a-1.0.0.zip")),
            ("escape", lambda c: c["files"].update({"../lib.rt": "0"*64})),
            ("untrusted scheme", lambda c: c.update(url="file:///tmp/archive.zip")),
            ("missing license", lambda c: c["files"].pop("LICENSE")),
            ("case collision", lambda c: c["files"].update({"codec/WIRE/src/lib.rt": "0"*64})),
        ):
            with self.subTest(kind=kind):
                path.write_bytes(original)
                self.edit("catalog.json", change)
                with self.assertRaises(ValueError):
                    public_files(self.root)

    def test_bad_descriptions(self):
        path = self.entry / "details.json"
        original = path.read_bytes()
        for change in (
            lambda c: c.update(install="untrusted-command"),
            lambda c: c.update(author_url="https://github.com/another"),
            lambda c: c["libraries"]["wire"].update(summary="control\x1bcharacter"),
            lambda c: c["libraries"]["wire"].update(docs="javascript:ignored"),
        ):
            path.write_bytes(original)
            self.edit("details.json", change)
            with self.assertRaises(ValueError):
                public_files(self.root)

    def test_duplicate_json_field(self):
        (self.entry / "catalog.json").write_text('{"files":{},"files":{}}')
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            public_files(self.root)
