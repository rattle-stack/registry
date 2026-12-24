"""Exercise the publication check entirely offline."""
from io import BytesIO
import unittest
from unittest.mock import patch
from scripts import check_live as live


class LiveChecks(unittest.TestCase):
    def test_same_size_edit_and_trailing_bytes_both_fail(self):
        for data in (b"other", b"exact!"):
            stream = BytesIO(data)
            stream.status = 200
            with patch.object(live, "build_opener") as opener:
                opener.return_value.open.return_value = stream
                with self.assertRaisesRegex(ValueError, "status or bytes"):
                    live.check("index.json", b"exact")

    def test_only_unavailable_files_retry(self):
        calls = []
        def serve(name, data):
            calls.append(name)
            if name == "snapshot.zip" and calls.count(name) == 1:
                raise OSError("offline")
        with patch.object(live, "check", side_effect=serve):
            count = live.verify({"snapshot.zip": b"1", ".nojekyll": b"", "page": b"2"}, delays=(0, 0))
        self.assertEqual(count, 2)
        self.assertCountEqual(calls, ["snapshot.zip", "snapshot.zip", "page"])

    def test_final_failure_is_visible(self):
        with patch.object(live, "check", side_effect=ValueError("wrong")):
            with self.assertRaisesRegex(ValueError, "missing.json"):
                live.verify({"missing.json": b""}, delays=(0,))

    def test_unsafe_names_never_reach_the_opener(self):
        with patch.object(live, "build_opener", side_effect=AssertionError):
            for value in ("../a", "a//b", "/a", "a/../b", "a\\b"):
                with self.assertRaises(ValueError):
                    live.check(value, b"")
