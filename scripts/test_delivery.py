import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import delivery


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.issues = self.root / "issues"
        shutil.copytree(delivery.ROOT / "issues", self.issues)

    def test_conventional_titles(self):
        for title in [
            "feat(files): upload",
            "fix!: remove route",
            "ci(pr-title): enforce format",
            "docs: explain E05",
        ]:
            delivery.check_title(title)
        for title in [
            "E04-S04: hello",
            "random text",
            "feat: ",
            "feat(): bad",
            "FEAT: bad",
            "foo: bad",
            "fix:no space",
            "fix: a\nsecond line",
        ]:
            with self.subTest(title=title), self.assertRaises(ValueError):
                delivery.check_title(title)

    def test_rejects_drift_at_every_level(self):
        for pattern in ["E04*/E04-S01-*", "E04*/EPIC.md", "README.md"]:
            path = next(self.issues.glob(pattern))
            original = path.read_text()
            path.write_text(original.replace("Done", "Ready"))
            with self.subTest(pattern=pattern), self.assertRaises(ValueError):
                delivery.check(self.root)
            path.write_text(original)

    def test_missing_or_duplicate_row(self):
        index = self.issues / "README.md"
        text = index.read_text()
        row = next(line for line in text.splitlines() if line.startswith("| [E04-S01]"))
        for replacement in ("", row + "\n" + row):
            index.write_text(text.replace(row, replacement))
            with self.assertRaises(ValueError):
                delivery.check(self.root)

    def test_multi_story_sync_and_backlog(self):
        # Reset the fixture to a known partial state even after E05 ships.
        ledger = self.root / delivery.LEDGER
        ids = {"E05-S01", "E05-S02", "E05-S09"}
        ledger.write_text(
            "".join(i + "\n" for i in ledger.read_text().splitlines() if i not in ids)
        )
        for key in ids:
            story = next(self.issues.glob(f"E05*/{key}-*"))
            story.write_text(
                delivery.STATUS.sub("- **Status:** Ready", story.read_text())
            )
        delivery.check(self.root, sync=True)
        with self.assertRaisesRegex(ValueError, "E05-S09"):
            delivery.check(self.root, ids)
        delivery.check(self.root, complete=ids, sync=True)
        delivery.check(self.root, ids)
        self.assertIn(
            "**Status:** Done", next(self.issues.glob("E02*/EPIC.md")).read_text()
        )
        self.assertIn("Backlog", next(self.issues.glob("E02*/E02-S05-*")).read_text())

    def test_unknown_story_does_not_write(self):
        ledger = self.root / delivery.LEDGER
        before = ledger.read_bytes()
        with self.assertRaises(ValueError):
            delivery.check(self.root, complete=["E99-S99"], sync=True)
        self.assertEqual(before, ledger.read_bytes())

    def test_factory_group(self):
        task = self.root / "tasks/e05-s02"
        task.mkdir(parents=True)
        graph = {"tasks": [{"id": task.name, "stories": ["E05-S01", "E05-S09"]}]}
        (self.root / "graph.json").write_text(json.dumps(graph))
        self.assertEqual(
            delivery.factory_stories(task), {"E05-S01", "E05-S02", "E05-S09"}
        )

    def test_pr_sources_and_regression_guard(self):
        with patch(
            "delivery.git",
            side_effect=[
                "frontend/src/page.tsx",
                "E05-S03: queue",
                "issues/implemented.txt",
                "E04-S04",
            ],
        ):
            self.assertEqual(
                delivery.change(
                    "base",
                    "head",
                    "feat: E05-S04 download",
                    "factory/e05/s02-upload",
                    "Implements: E05-S01, E05-S09",
                ),
                {"E05-S01", "E05-S02", "E05-S09", "E05-S03", "E05-S04", "E04-S04"},
            )

    def test_planning_and_maintenance(self):
        with patch("delivery.git", side_effect=["issues/README.md", ""]):
            self.assertFalse(
                delivery.change("base", "head", "docs: plan E05-S01", "plan/e05")
            )
        with patch("delivery.git", side_effect=["backend/src/new.py", "", ""]):
            self.assertFalse(
                delivery.change(
                    "base", "head", "fix: typo", body="Maintenance: typo correction"
                )
            )
        with (
            patch("delivery.git", side_effect=["backend/src/new.py", ""]),
            self.assertRaises(ValueError),
        ):
            delivery.change("base", "head", "feat: upload")
        with self.assertRaises(ValueError):
            delivery.declared("Implements: E05-S01, invalid")

    def test_factory_completion_updates_every_summary(self):
        task = self.root / "tasks/e05-s02"
        task.mkdir(parents=True)
        group = ["E05-S01", "E05-S09", "E05-S02"]
        (self.root / "graph.json").write_text(
            json.dumps({"tasks": [{"id": task.name, "stories": group}]})
        )
        with (
            patch.object(delivery, "ROOT", self.root),
            patch("sys.argv", ["delivery", "complete", "--factory", str(task)]),
        ):
            delivery.main()
        delivery.check(self.root, group)
        for key in group:
            self.assertIn(
                "**Status:** Done", next(self.issues.glob(f"E05*/{key}-*")).read_text()
            )

    def test_previous_completion_cannot_disappear(self):
        with patch(
            "delivery.git",
            side_effect=["issues/implemented.txt", "issues/implemented.txt", "E04-S04"],
        ):
            required = delivery.change("base", "head", "docs: update status")
        ledger = self.root / delivery.LEDGER
        ledger.write_text(ledger.read_text().replace("E04-S04\n", ""))
        story = next(self.issues.glob("E04*/E04-S04-*"))
        story.write_text(
            story.read_text().replace("**Status:** Done", "**Status:** Ready")
        )
        delivery.check(self.root, sync=True)
        with self.assertRaisesRegex(ValueError, "E04-S04"):
            delivery.check(self.root, required)
