import tempfile
import unittest
from pathlib import Path

from reelskit.project.assets import (
    AssetRecord,
    load_manifest,
    safe_relative_path,
    save_manifest,
    scan,
    verify,
)
from support import touch


class AssetTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.font = touch(self.root / "fonts" / "a.ttf")

    def test_path_traversal_is_rejected(self) -> None:
        for path in ("../secret.ttf", "/etc/passwd", "C:/x.ttf", "a/../../b"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                safe_relative_path(path)

    def test_missing_license_and_changed_file_are_reported(self) -> None:
        problems = "\n".join(verify(self.root, [AssetRecord("font-a", "font", "fonts/a.ttf", "0" * 64)]))
        self.assertIn("missing license", problems)
        self.assertIn("SHA-256 does not match", problems)

    def test_scan_keeps_metadata_from_the_manifest(self) -> None:
        save_manifest(self.root, [AssetRecord("mine", "font", "fonts/a.ttf", "0" * 64, license="OFL-1.1")])
        records = scan(self.root)
        self.assertEqual((records[0].id, records[0].license), ("mine", "OFL-1.1"))
        self.assertEqual(verify(self.root, records), [])

    def test_files_with_the_same_name_get_unique_ids(self) -> None:
        for name in ("logo.svg", "logo.png", "dark/logo.png", "light/logo.png", "logo"):
            touch(self.root / "brand" / name)
        self.font.unlink()
        records = scan(self.root)
        self.assertEqual(len({record.id for record in records}), 5)
        self.assertEqual(verify(self.root, records), [])
        save_manifest(self.root, records)
        self.assertEqual(scan(self.root), records)

    def test_a_new_file_never_takes_an_id_from_the_manifest(self) -> None:
        touch(self.root / "brand" / "logo.svg")
        save_manifest(self.root, scan(self.root))
        touch(self.root / "brand" / "logo.png")
        ids = {record.path: record.id for record in scan(self.root)}
        self.assertEqual((ids["brand/logo.svg"], ids["brand/logo.png"]), ("brand-logo", "brand-logo-png"))

    def test_repeated_ids_from_an_older_manifest_are_repaired(self) -> None:
        paths = ("brand/logo.png", "brand/logo.svg")
        for path in paths:
            touch(self.root / path)
        self.font.unlink()
        save_manifest(self.root, [AssetRecord("brand-logo", "brand", path, "", source="me") for path in paths])
        records = scan(self.root)
        self.assertEqual([record.id for record in records], ["brand-logo", "brand-logo-svg"])
        self.assertEqual([record.source for record in records], ["me", "me"])

    def test_missing_files_are_optional_in_clean_clones(self) -> None:
        save_manifest(self.root, [AssetRecord("mine", "font", "fonts/a.ttf", "0" * 64, license="OFL-1.1")])
        records = scan(self.root)
        self.font.unlink()
        self.assertEqual(verify(self.root, records), ["mine: missing file fonts/a.ttf"])
        self.assertEqual(verify(self.root, records, require_files=False), [])

    def test_manifest_round_trip(self) -> None:
        records = [AssetRecord("copy-1", "copy", "copy/a.txt", "f" * 64, tags=("hook",))]
        save_manifest(self.root, records)
        self.assertEqual(load_manifest(self.root), records)

    def test_system_and_dot_files_are_skipped_and_pruned_from_old_manifest(self) -> None:
        for rel in (
            "fonts/.DS_Store",
            "fonts/.gitkeep",
            "fonts/.cache/x.ttf",
            "photos/Thumbs.db",
            "photos/desktop.ini",
        ):
            touch(self.root / rel)
        save_manifest(
            self.root,
            [
                AssetRecord("font-.ds_store", "font", "fonts/.DS_Store", "0" * 64),
                AssetRecord("font-cached", "font", "fonts/.cache/x.ttf", "0" * 64),
                AssetRecord("photo-thumbs", "photo", "photos/Thumbs.db", "0" * 64),
            ],
        )
        records = scan(self.root)
        self.assertEqual([record.path for record in records], ["fonts/a.ttf"])


if __name__ == "__main__":
    unittest.main()
