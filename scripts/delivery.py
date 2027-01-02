"""Deterministic story and pull request checks. Requires only Python 3.11+."""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEDGER = Path("issues/implemented.txt")
TITLE = re.compile(
    r"(?:build|chore|ci|docs|feat|fix|perf|refactor|revert|style|test)"
    r"(?:\([\w./-]+\))?!?: \S[^\r\n]*"
)
STORY = re.compile(r"E\d{2}-S\d{2}")
REFERENCE = re.compile(r"(?<![a-z0-9])E(\d{2})[-/ ]S(\d{2})(?![a-z0-9])", re.IGNORECASE)
STATUS = re.compile(
    r"^- \*\*Status:\*\* (Done|Ready|Draft|In progress|Backlog(?: \([^\n]+\))?)$",
    re.MULTILINE,
)
ROW = re.compile(
    r"^\| \[(E\d{2}(?:-S\d{2})?)\]\(([^)]+)\) (\| .*?\| )([^|]+) \|$", re.MULTILINE
)


def check_title(title):
    if not TITLE.fullmatch(title) or title != title.strip():
        raise ValueError(
            "Expected type(scope)!: description, e.g. feat(files): upload a file"
        )


def ids(text):
    return {f"E{epic}-S{story}" for epic, story in REFERENCE.findall(text)}


def declared(body):
    result = set()
    for line in body.splitlines():
        if line.lower().startswith("implements:"):
            tokens = line.split(":", 1)[1].replace(",", " ").upper().split()
            if not tokens or not all(STORY.fullmatch(t) for t in tokens):
                raise ValueError("Use Implements: E05-S01, E05-S09, E05-S02")
            result.update(tokens)
    return result


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True)


def change(base, head, title="", branch="", body="", *, push=False):
    required = declared(body)
    paths = git("diff", "--name-only", "--no-renames", f"{base}...{head}").splitlines()
    product = any(
        p.startswith(("backend/src/", "backend/alembic/", "frontend/src/"))
        for p in paths
    )
    feature = title.startswith(("feat:", "feat(", "feat!"))
    if (
        product
        or feature
        or branch.startswith("factory/")
        or (ids(branch) and not branch.startswith("plan/"))
    ):
        required |= ids(title) | ids(branch)
        commits = git(
            "log",
            "--no-merges",
            "--format=%s%n%(trailers:key=Implements)",
            f"{base}..{head}",
        )
        for line in commits.splitlines():
            required |= ids(line)
        if (
            not required
            and not push
            and (feature or not re.search(r"^Maintenance: \S.+$", body, re.MULTILINE))
        ):
            raise ValueError(
                "Identify all implemented stories with Implements: E##-S## or explain non-story work with Maintenance: <reason>"
            )
    if (
        LEDGER.as_posix()
        in git("ls-tree", "--name-only", base, "--", str(LEDGER)).splitlines()
    ):
        required.update(git("show", f"{base}:{LEDGER}").splitlines())
    return required


def factory_stories(directory):
    task = Path(directory)
    graph = json.loads((task.parent.parent / "graph.json").read_text())
    entry = next((t for t in graph["tasks"] if t["id"] == task.name), None)
    if entry is None:
        raise ValueError(f"Unknown Factory task {task.name}")
    required = (
        ids(task.name) | ids(entry.get("branch", "")) | ids(entry.get("title", ""))
    )
    if "stories" not in entry and not required:
        raise ValueError(
            "Set graph task stories to the completed IDs, or [] for maintenance"
        )
    stories = entry.get("stories", [])
    if not isinstance(stories, list) or not all(
        isinstance(s, str) and STORY.fullmatch(s) for s in stories
    ):
        raise ValueError("Invalid graph stories, expected a list of E##-S## IDs")
    return required.union(stories)


def check(root, required=(), complete=(), sync=False):
    issues = root / "issues"
    ledger = (root / LEDGER).read_text().splitlines()
    if len(set(ledger)) != len(ledger) or not all(STORY.fullmatch(s) for s in ledger):
        raise ValueError(f"{LEDGER}: expected one unique E##-S## per line")
    if not all(STORY.fullmatch(s) for s in complete):
        raise ValueError("Use full story IDs, e.g. E05-S01")
    done = set(ledger).union(complete)
    errors = []
    updates = {}
    expected = {}
    counts = {}
    paths = {}
    index = issues / "README.md"

    def status(path, key):
        text = path.read_text()
        if (
            not text.startswith(f"# {key} ")
            or len(STATUS.findall(text)) != 1
            or text.count("- **Status:**") != 1
        ):
            raise ValueError(f"{path}: expected heading for {key} and one valid status")
        return STATUS.findall(text)[0].split(" (")[0]

    def expect(path, key, state, value):
        if key in expected:
            raise ValueError(f"Duplicate ID {key}")
        paths[key] = path
        expected[key] = value
        if state != value:
            errors.append(f"{path.name}: {key} must be {value}")
            updates[path] = STATUS.sub(
                f"- **Status:** {value}", updates.get(path, path.read_text())
            )

    def table(path, keys):
        seen = set()

        def row(match):
            key, link, middle, actual = match.groups()
            if (
                key not in keys
                or key in seen
                or str(paths[key].relative_to(path.parent)) != link
            ):
                raise ValueError(f"{path}: duplicate, unexpected or mislinked {key}")
            seen.add(key)
            if key in counts and middle.split("|")[-2].strip() != str(counts[key]):
                raise ValueError(f"{path}: incorrect story count for {key}")
            if actual != expected[key]:
                errors.append(
                    f"{path.relative_to(root)}: {key} is {actual}, expected {expected[key]}"
                )
            return f"| [{key}]({link}) {middle}{expected[key]} |"

        text = path.read_text()
        updated = ROW.sub(row, text)
        if keys - seen:
            raise ValueError(f"{path}: missing rows {sorted(keys - seen)}")
        if updated != text:
            updates[path] = updated

    for directory in sorted(issues.glob("E[0-9][0-9]-*")):
        epic = directory.name[:3]
        doc = directory / "EPIC.md"
        members = set()
        for path in sorted(directory.glob("E*-S*.md")):
            key = path.name[:7]
            if (
                not STORY.fullmatch(key)
                or not path.name.startswith(key + "-")
                or key[:3] != epic
            ):
                raise ValueError(f"{path}: wrong story ID")
            state = status(path, key)
            if state == "Done" and key not in done:
                raise ValueError(
                    f"{key}: missing from {LEDGER}. Run delivery.py complete {key}"
                )
            expect(path, key, state, "Done" if key in done else state)
            members.add(key)
        if not members:
            raise ValueError(f"No stories for {epic}")
        counts[epic] = len(members)
        table(doc, members)
        active = {key for key in members if expected[key] != "Backlog"}
        state = status(doc, epic)
        if not active:
            target = "Backlog"
        elif active <= done:
            target = "Done"
        elif active & done or any(expected[k] == "In progress" for k in active):
            target = "In progress"
        else:
            target = "Ready" if all(expected[k] == "Ready" for k in active) else "Draft"
        expect(doc, epic, state, target)
    if not counts:
        raise ValueError("No epics found")
    table(index, set(expected))
    unknown = done - (set(expected) - set(counts))
    if unknown:
        raise ValueError(f"Unknown implemented IDs {sorted(unknown)}")
    missing = set(required) - done
    if missing:
        errors.append("Missing completed stories: " + ", ".join(sorted(missing)))
    if sync:
        for path, text in updates.items():
            path.write_text(text)
        (root / LEDGER).write_text("".join(key + "\n" for key in sorted(done)))
    elif errors:
        raise ValueError("\n".join(errors))
    return (
        f"{len(counts)} epics, {sum(counts.values())} stories, {len(done)} implemented"
    )


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("title").add_argument("title")
    sub.add_parser("sync")
    finish = sub.add_parser("complete")
    finish.add_argument("stories", nargs="*")
    finish.add_argument("--factory", type=Path)
    lint = sub.add_parser("check")
    lint.add_argument("--event", type=Path)
    lint.add_argument("--factory", type=Path)
    lint.add_argument("--require", nargs="+", default=[])
    args = parser.parse_args()
    if args.command == "title":
        check_title(args.title)
    elif args.command == "check":
        required = set(args.require)
        if args.factory:
            required |= factory_stories(args.factory)
        if args.event:
            event = json.loads(args.event.read_text())
            if "pull_request" in event:
                pr = event["pull_request"]
                required |= change(
                    pr["base"]["sha"],
                    pr["head"]["sha"],
                    pr["title"],
                    pr["head"]["ref"],
                    pr["body"] or "",
                )
            elif event.get("before", "").strip("0"):
                required |= change(
                    event["before"],
                    event["after"],
                    push=True,
                )
        print(check(ROOT, required))
    else:
        completed = set()
        if args.command == "complete":
            completed.update(args.stories)
            if args.factory:
                completed |= factory_stories(args.factory)
            elif not completed:
                parser.error("complete requires story IDs or --factory TASK_DIR")
        print(check(ROOT, complete=completed, sync=True))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
