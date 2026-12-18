import tempfile
import unittest
from pathlib import Path
from scripts.verify_artifacts import asset_budget, snapshot, verify, separate_manifest


class ArtifactTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "payload"
        self.root.mkdir()

    def write(self, name, data=b"abc"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def test_inclusive_limit(self):
        self.write("nested/a", b"123")
        self.assertEqual(asset_budget(self.root, 3, 1)["largest_bytes"], 3)

    def test_oversize(self):
        self.write("a", b"1234")
        with self.assertRaises(ValueError):
            asset_budget(self.root, 3, 1)

    def test_file_count(self):
        self.write("a")
        self.write("b")
        with self.assertRaises(ValueError):
            asset_budget(self.root, 3, 1)

    def test_empty(self):
        with self.assertRaises(ValueError):
            asset_budget(self.root)

    def test_verified_checkpoint(self):
        self.write("nested/a")
        self.assertEqual(verify(self.root, snapshot(self.root)), {"verified_files": 1})

    def test_same_size_corruption(self):
        self.write("a", b"abc")
        saved = snapshot(self.root)
        self.write("a", b"abd")
        with self.assertRaises(ValueError):
            verify(self.root, saved)

    def test_extra_file(self):
        self.write("a")
        saved = snapshot(self.root)
        self.write("b")
        with self.assertRaises(ValueError):
            verify(self.root, saved)

    def test_missing_file(self):
        a = self.write("a")
        self.write("b")
        saved = snapshot(self.root)
        a.unlink()
        with self.assertRaises(ValueError):
            verify(self.root, saved)

    def test_manifest_outside(self):
        with self.assertRaises(ValueError):
            separate_manifest(self.root, self.root / "manifest.json")
        separate_manifest(self.root, Path(self.temp.name) / "manifest.json")


if __name__ == "__main__":
    unittest.main()
