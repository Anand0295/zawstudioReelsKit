import shutil
import tempfile
import unittest
from pathlib import Path

from reelskit.agents.skills import discover, parse_frontmatter
from reelskit.agents.sync import RECORD_NAME, sync
from support import ROOT, touch

SKILL = b"---\nname: demo\ndescription: Demo skill.\n---\n"


class SkillTests(unittest.TestCase):
    def test_repository_skills_are_valid(self) -> None:
        skills, problems = discover(ROOT)
        self.assertEqual(problems, [])
        self.assertGreaterEqual(len(skills), 8)

    def test_folded_description_is_joined(self) -> None:
        fields = parse_frontmatter("---\nname: demo\ndescription: >-\n  first line\n  second line\n---\n# Title\n")
        self.assertEqual(fields, {"name": "demo", "description": "first line second line"})

    def test_missing_header_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            parse_frontmatter("no header")


class SyncTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.root / ".agents" / "skills"
        self.target = self.root / ".claude" / "skills"
        touch(self.source / "demo" / "SKILL.md", SKILL)

    def test_skills_are_copied_for_claude_code(self) -> None:
        self.assertEqual(sync("claude-code", self.root).copied, [self.target / "demo"])
        self.assertEqual((self.target / "demo" / "SKILL.md").read_bytes(), SKILL)

    def test_codex_needs_no_copy(self) -> None:
        self.assertEqual(sync("codex", self.root), ([], []))

    def test_renamed_skill_leaves_no_old_copy(self) -> None:
        sync("claude-code", self.root)
        (self.source / "demo").rename(self.source / "fresh")
        touch(self.source / "fresh" / "SKILL.md", SKILL.replace(b"name: demo", b"name: fresh"))
        self.assertEqual(sync("claude-code", self.root), ([self.target / "fresh"], [self.target / "demo"]))
        self.assertFalse((self.target / "demo").exists())

    def test_removed_file_disappears_from_the_copy(self) -> None:
        extra = touch(self.source / "demo" / "references" / "old.md")
        sync("claude-code", self.root)
        self.assertTrue((self.target / "demo" / "references" / "old.md").is_file())
        extra.unlink()
        sync("claude-code", self.root)
        self.assertFalse((self.target / "demo" / "references").exists())
        self.assertTrue((self.target / "demo" / "SKILL.md").is_file())

    def test_files_of_the_user_are_never_touched(self) -> None:
        mine = touch(self.target / "mine" / "SKILL.md", b"my skill")
        sync("claude-code", self.root)
        note = touch(self.target / "demo" / "note.md", b"my note")
        shutil.rmtree(self.source / "demo")
        touch(self.source / "other" / "SKILL.md", SKILL.replace(b"name: demo", b"name: other"))
        sync("claude-code", self.root)
        self.assertEqual((mine.read_bytes(), note.read_bytes()), (b"my skill", b"my note"))
        self.assertFalse((self.target / "demo" / "SKILL.md").exists())

    def test_a_skill_of_the_user_with_the_same_name_is_not_overwritten(self) -> None:
        mine = touch(self.target / "demo" / "SKILL.md", b"my skill")
        with self.assertRaisesRegex(ValueError, "was not created by a sync"):
            sync("claude-code", self.root)
        self.assertEqual(mine.read_bytes(), b"my skill")

    def test_copies_from_an_older_version_are_adopted(self) -> None:
        touch(self.target / "demo" / "SKILL.md", SKILL)
        self.assertEqual(sync("claude-code", self.root).copied, [self.target / "demo"])

    def test_record_cannot_point_outside_the_folder(self) -> None:
        outside = touch(self.root / "important.txt")
        touch(self.target / RECORD_NAME, b'{"files": ["../../important.txt"]}')
        with self.assertRaisesRegex(ValueError, "damaged"):
            sync("claude-code", self.root)
        self.assertTrue(outside.is_file())

    def test_unknown_agent_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            sync("unknown", self.root)


if __name__ == "__main__":
    unittest.main()
