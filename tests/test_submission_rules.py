"""Regression tests for PR routing and self-reported submission metadata."""
import contextlib
import fnmatch
import io
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import collect_submission  # noqa: E402
import collect_training  # noqa: E402
import submission_meta as meta  # noqa: E402
import update_leaderboard as board  # noqa: E402

WORKFLOWS = ROOT / ".github/workflows"
# Files changed by the open Training-001 PR #48 (read from GitHub, 2026-12-20).
PR48 = ["training/formal/README.md", "training/formal/evidence.json", "training/formal/proof.sv",
        "training/formal/prove.py", "training/formal/test_prove.py"]
FULL = "Model: Example Model 1\nEffort: high\nDiscovery: GitHub\n"
HEADER = ("---\nspec: submission.md/v1\nproblem: ../../PROBLEM.md\ntitle: t\nauthor: a\n"
          "date: 2026-12-21\nresults:\n  - track: inference-002\n    value: 1500\ncode: ./\n---\n\n")
NOTE = HEADER + FULL  # a complete note for a new PR


def pr_paths(workflow):
    """Return the pull_request path globs of a workflow file (flow-style list)."""
    text = (WORKFLOWS / workflow).read_text(encoding="utf-8")
    m = re.search(r"^  pull_request:\n(?:    .*\n)*?    paths: \[(.*)\]$", text, re.M)
    if not m:
        return []
    return [p.strip().strip("'\"") for p in m[1].split(",")]


def triggered(workflow, files):
    return any(fnmatch.fnmatchcase(f, g) for f in files for g in pr_paths(workflow))


class RoutingTests(unittest.TestCase):
    def test_training_pr_gets_its_own_check(self):
        self.assertTrue(triggered("training-check.yml", PR48))

    def test_training_pr_does_not_hit_the_dot8_judge(self):
        # The dot8 judge would reject a training PR; it must stay scoped to submissions.
        self.assertFalse(triggered("fast-judge.yml", PR48))
        self.assertTrue(triggered("fast-judge.yml", ["submissions/a/dot8.sv"]))

    def test_inference_pr_does_not_hit_the_training_check(self):
        self.assertFalse(triggered("training-check.yml", ["submissions/a/dot8.sv"]))

    def test_judge_passes_pr_number_to_collector(self):
        text = (WORKFLOWS / "fast-judge.yml").read_text(encoding="utf-8")
        self.assertIn('collect_submission.py --pr "$PR_NUMBER"', text)

    def test_training_check_never_executes_contributor_files(self):
        text = (WORKFLOWS / "training-check.yml").read_text(encoding="utf-8")
        self.assertIn("ref: ${{ github.event.pull_request.base.sha || github.sha }}", text)
        self.assertNotIn("training/formal", text)
        self.assertNotIn("checkout@11bd71901bbe5b1630ceea73d27597364c9af683\n        with:\n          ref: ${{ github.event.pull_request.head", text)


class MetaTests(unittest.TestCase):
    def test_parse_all_three(self):
        self.assertEqual(meta.fields(FULL), dict(model="Example Model 1", effort="high", discovery="GitHub"))

    def test_rejects_links_and_free_text(self):
        bad = "Model: [x](https://e.com)\nEffort: <b>\nDiscovery: https://example.com\n"
        self.assertEqual(meta.fields(bad), {})
        self.assertEqual(meta.missing(bad), ["Model", "Effort", "Discovery"])

    def test_template_placeholders_count_as_missing(self):
        template = (ROOT / "templates/SUBMISSION.md.template").read_text(encoding="utf-8")
        self.assertEqual(meta.missing(template), ["Model", "Effort"])
        filled = template.replace("REPLACE_WITH_MODEL_OR_none", "none").replace("REPLACE_WITH_EFFORT_OR_unknown", "unknown")
        self.assertEqual(meta.missing(filled), [])
        self.assertIsNotNone(meta.v1_problem(filled))  # value: null still blocks
        self.assertIsNone(meta.v1_problem(filled.replace("value: null", "value: 1500")))

    def test_length_limit(self):
        self.assertNotIn("model", meta.fields("Model: " + "a" * 65))
        self.assertIn("model", meta.fields("Model: " + "a" * 64))

    def test_crlf(self):
        self.assertEqual(meta.missing(FULL.replace("\n", "\r\n")), [])

    def test_grandfathering_cutoff(self):
        for pr in (47, 48, 49, 50, meta.REQUIRED_AFTER_PR):
            self.assertFalse(meta.required(pr), pr)
        self.assertTrue(meta.required(meta.REQUIRED_AFTER_PR + 1))


def git(cwd, *args):
    return subprocess.check_output(["git", *args], cwd=cwd, text=True).strip()


class Repo:
    """Throwaway repository with a base commit and one PR head."""

    def __init__(self, tmp, files, base_files=None):
        self.root = Path(tmp)
        self.root.mkdir(parents=True, exist_ok=True)
        git(self.root, "init", "-q", "-b", "main")
        git(self.root, "config", "user.email", "t@example.com")
        git(self.root, "config", "user.name", "t")
        for path, data in (base_files or {"training/gradient_accumulator.sv": "module m; endmodule\n",
                                          "README.md": "x\n"}).items():
            self.put(path, data)
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "base")
        self.base = git(self.root, "rev-parse", "HEAD")
        for path, data in files.items():
            self.put(path, data)
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "head", "--allow-empty")
        self.head = git(self.root, "rev-parse", "HEAD")

    def put(self, path, data):
        p = self.root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, bytes):
            p.write_bytes(data)
        else:
            p.write_text(data)


@contextlib.contextmanager
def inside(path):
    old = os.getcwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(old)


class CollectSubmissionTests(unittest.TestCase):
    def run_check(self, pr, note):
        files = {"submissions/x-1/dot8.sv": "module dot8; endmodule\n"}
        if note is not None:
            files["submissions/x-1/SUBMISSION.md"] = note
        with tempfile.TemporaryDirectory() as tmp, inside(tmp):
            repo = Repo(tmp, files)
            return collect_submission.check(repo.head, repo.base, pr)

    def test_new_pr_with_all_fields(self):
        self.assertEqual(self.run_check(meta.REQUIRED_AFTER_PR + 1, NOTE + "# Notes\n"),
                         "submissions/x-1/dot8.sv")

    def test_new_pr_missing_fields_rejected(self):
        for note in (None, HEADER + "Model: A\nDiscovery: GitHub\n", HEADER + "Effort: high\nDiscovery: GitHub\n",
                     HEADER + "Model: A\nEffort: high\nDiscovery: my blog\n"):
            with self.assertRaises(SystemExit) as ctx:
                self.run_check(meta.REQUIRED_AFTER_PR + 1, note)
            self.assertIn("CONTRIBUTING.md", str(ctx.exception))

    def test_open_prs_are_grandfathered(self):
        # PRs 47, 49 and 50 were opened before the rule and declare at most Model/Discovery.
        for pr, note in ((47, "Model: Gemini + DeepSeek\n"), (49, "Model: Sibyl_MathArc\nDiscovery: OpenChallengeList\n"),
                         (50, "Model: OpenAI Codex\n"), (49, None)):
            self.assertEqual(self.run_check(pr, note), "submissions/x-1/dot8.sv")

    def test_existing_main_submissions_still_valid(self):
        # Every SUBMISSION.md already on main must keep validating under its PR number.
        notes = sorted((ROOT / "submissions").glob("*/SUBMISSION.md"))
        self.assertGreater(len(notes), 5)
        for note in notes:
            data = note.read_bytes()
            if len(data) > 65536:
                # Publishing prepends a verification header to merged notes, so a
                # note can outgrow the intake limit after merge. Intake saw the original.
                continue
            self.assertEqual(self.run_check(31, data), "submissions/x-1/dot8.sv")

    def test_new_pr_needs_v1_header_same_as_qualification(self):
        # challenge-qualification.yml runs check_challenge_standard.py on every note
        # as soon as a submission merges, so intake applies the very same v1 check.
        good = NOTE
        for ok in (good, good.replace("    value: 1500", "    value: 1500 # measured"),
                   good.replace("author: a", "authors: [a, b]")):
            self.assertEqual(self.run_check(meta.REQUIRED_AFTER_PR + 1, ok), "submissions/x-1/dot8.sv")
        for bad in (FULL,                                                   # no header at all
                    "---\n" + FULL + "---\n",
                    good.replace("spec: submission.md/v1", "spec: v2"),
                    good.replace("code: ./", "code: ./\nspec: v2"),           # repeated key, YAML keeps last
                    good.replace("problem: ../../PROBLEM.md", "problem: x.md"),
                    good.replace("problem: ../../PROBLEM.md", 'problem: "tmp\\0/../../../PROBLEM.md"'),
                    good.replace("problem: ../../PROBLEM.md", "problem: ./../../PROBLEM.md"),
                    good.replace("    value: 1500", "    value: .inf"),
                    good.replace("    value: 1500", "    value: .nan"),
                    good.replace("author: a\n", ""),
                    good.replace("author: a", "author: null"),
                    good.replace("author: a", "author: ''"),
                    good.replace("    value: 1500", "    value: fast"),
                    good.replace("    value: 1500", "    value: null # replace"),
                    good.replace("    value: 1500", "    value: true"),
                    good.replace("track: inference-002", "track: other"),
                    good.replace("results:\n  - track: inference-002\n    value: 1500", "results: []"),
                    good.replace("title: t", "title: [unclosed"),
                    good.replace("title: t", "title: a---b"),              # qualification splits on ---
                    good.replace("track: inference-002", "track: [inference-002]"),
                    good.replace("    value: 1500", "    value: !!int"),           # malformed typed scalar
                    good.replace("\n", "\r\n"),                             # the publisher detects headers by LF
                    good.replace("\n", "\r")):
            with self.assertRaises(SystemExit, msg=repr(bad[:60])):
                self.run_check(meta.REQUIRED_AFTER_PR + 1, bad)
        # Grandfathered PRs keep the old behaviour.
        self.assertEqual(self.run_check(49, "---\n" + FULL + "---\n"), "submissions/x-1/dot8.sv")

    def test_yaml_aliases_rejected_at_intake(self):
        # Shared containers via anchors/aliases make a depth walk explode; no note uses them.
        fan = "code: ./\nl0: &a0 [0]\n" + "".join(
            "l%d: &a%d [%s]\n" % (i, i, ", ".join(["*a%d" % (i - 1)] * 9)) for i in range(1, 8))
        note = NOTE.replace("code: ./\n", fan)
        self.assertIn("alias", str(meta.v1_problem(note)))
        self.assertFalse(meta.too_deep([[1]] * 3))

    def test_huge_integer_is_a_number_not_a_crash(self):
        self.assertIsNone(meta.v1_problem(NOTE.replace("    value: 1500", "    value: 1" + "0" * 309)))

    def test_qualification_is_not_stricter_for_legacy_notes(self):
        # Grandfathered notes passed the old qualification; merging them must not fail now.
        for legacy in (NOTE.replace("problem: ../../PROBLEM.md", "problem: ./../../PROBLEM.md"),
                       NOTE.replace("    value: 1500", "    value: .inf")):
            self.assertIsNone(meta.v1_problem(legacy, strict=False))
            self.assertIsNotNone(meta.v1_problem(legacy))
        # Strict intake is a superset: anything it accepts, qualification accepts.
        self.assertIsNone(meta.v1_problem(NOTE, strict=False))
        self.assertIsNotNone(meta.v1_problem(FULL, strict=False))

    def test_qualification_uses_the_same_check(self):
        import check_challenge_standard as qual
        self.assertIs(qual.submission_meta.v1_problem, meta.v1_problem)
        # Ranked notes have a published header; pending merged notes may not yet.
        # Run the production command in its own process, as the publish job does.
        out = subprocess.run([sys.executable, str(ROOT / "tools/check_challenge_standard.py"), "--ranked-only"],
                             capture_output=True, text=True, timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr[-1000:])

    def test_deeply_nested_header_rejected_at_intake(self):
        # Deep nesting parses at intake but can exhaust the stack in a deeper caller,
        # so strict intake caps it well below any parser limit.
        for depth in (12, 489):
            deep = NOTE.replace("code: ./", "code: ./\nextra: " + "[" * depth + "0" + "]" * depth)
            with self.assertRaises(SystemExit):
                self.run_check(meta.REQUIRED_AFTER_PR + 1, deep)
            self.assertIsNotNone(meta.v1_problem(deep))
        shallow = NOTE.replace("code: ./", "code: ./\nextra: {a: [1, {b: 2}]}")
        self.assertEqual(self.run_check(meta.REQUIRED_AFTER_PR + 1, shallow), "submissions/x-1/dot8.sv")

    def test_new_pr_note_must_be_utf8(self):
        with self.assertRaises(SystemExit):
            self.run_check(meta.REQUIRED_AFTER_PR + 1, NOTE.encode() + b"\xff\xfe\n")

    def test_path_rules_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp, inside(tmp):
            repo = Repo(tmp, {"submissions/x-1/dot8.sv": "m\n", "tools/x.py": "x\n"})
            with self.assertRaises(SystemExit):
                collect_submission.check(repo.head, repo.base, 49)


class CollectTrainingTests(unittest.TestCase):
    def manifest(self, files):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Repo(tmp, files)
            return collect_training.check(repo.head, repo.base, cwd=repo.root)

    def test_pr48_shape_accepted(self):
        files = {p: "text \u00b7 \u2212 ok\n" for p in PR48}  # PR #48's README uses UTF-8 punctuation
        out = self.manifest(files)
        self.assertEqual([f["path"] for f in out["files"]], sorted(PR48))
        self.assertFalse(out["executed"])
        self.assertIsNone(out["score"])

    def test_rejections(self):
        cases = [
            {"training/gradient_accumulator.sv": "module changed; endmodule\n"},  # reference modified
            {"training/formal/a.py": "x\n", "tools/fast_judge.py": "x\n"},      # outside training
            {"training/a.py": "x\n"},                                            # no folder
            {"training/formal/deep/a.py": "x\n"},                                # too deep
            {"training/formal/a.py": b"\xff\xfe binary\n"},                    # not UTF-8 text
            {"training/formal/a.py": b"nul\x00byte\n"},                        # control byte
            {"training/formal/a.py": "x" * 65537},                               # too large
            {".github/workflows/x.yml": "x\n"},
            {},                                                                  # nothing added
        ]
        for files in cases:
            with self.assertRaises(SystemExit, msg=str(list(files))):
                self.manifest(files)

    def test_existing_folder_rejected(self):
        # Adding a file to a training folder already on the base would let a PR
        # extend someone else's merged proof; the folder must be new.
        base = {"training/gradient_accumulator.sv": "module m; endmodule\n",
                "training/formal/README.md": "merged\n"}
        with tempfile.TemporaryDirectory() as tmp:
            repo = Repo(tmp, {"training/formal/extra.py": "x\n"}, base_files=base)
            with self.assertRaises(SystemExit):
                collect_training.check(repo.head, repo.base, cwd=repo.root)
            ok = Repo(tmp + "/b", {"training/other/extra.py": "x\n"}, base_files=base)
            self.assertEqual(collect_training.check(ok.head, ok.base, cwd=ok.root)["status"], "structure-ok")

    def test_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Repo(tmp, {})
            (repo.root / "training/formal").mkdir(parents=True)
            os.symlink("../gradient_accumulator.sv", repo.root / "training/formal/link.sv")
            git(repo.root, "add", "-A")
            git(repo.root, "commit", "-qm", "link")
            with self.assertRaises(SystemExit):
                collect_training.check(git(repo.root, "rev-parse", "HEAD"), repo.base, cwd=repo.root)


class BoardTests(unittest.TestCase):
    def setUp(self):
        self.record = next(r for r in board.load(board.BOARD)["records"] if r["pr"] == 18)

    def test_declarations_include_effort(self):
        self.assertEqual(board.declarations(FULL),
                         dict(model="Example Model 1 (self-reported)", effort="high", discovery="GitHub"))

    def test_effort_validated(self):
        board.validate(dict(self.record))                      # old record without effort
        board.validate(dict(self.record, effort=None))
        board.validate(dict(self.record, effort="xhigh"))
        with self.assertRaises(ValueError):
            board.validate(dict(self.record, effort="[x](https://e.com)"))

    def test_publisher_header_rule_unchanged(self):
        # Intake rejects CR line endings for new notes, so the publisher keeps its
        # exact pre-PR rule: skip only a note that opens with b"---\n".
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp, patch.object(board, "ROOT", Path(tmp)):
            note = Path(tmp) / "submissions/x-1/SUBMISSION.md"
            note.parent.mkdir(parents=True)
            note.write_bytes(NOTE.encode())
            board.complete_notes([dict(path="submissions/x-1/dot8.sv", pr=60, author="a", cells=1,
                                       merged_at="2026-12-21T00:00:00Z", ci_run=1)])
            self.assertEqual(note.read_bytes(), NOTE.encode())
            # Legacy CRLF/CR blocks still get the generated header, as before.
            for legacy in (b"---\r\nModel: Legacy\r\n---\r\n", b"---\rModel: Legacy\r---\r",
                           NOTE.replace("\n", "\r\n").encode()):
                note.write_bytes(legacy)
                board.complete_notes([dict(path="submissions/x-1/dot8.sv", pr=60, author="a", cells=1,
                                           merged_at="2026-12-21T00:00:00Z", ci_run=1)])
                out = note.read_bytes()
                self.assertTrue(out.startswith(b"---\nspec: submission.md/v1\n") and out.endswith(legacy))
            # And an LF note that opens with --- is left alone, exactly as before this PR.
            note.write_bytes(b"---\nModel: Legacy\n---\n")
            board.complete_notes([dict(path="submissions/x-1/dot8.sv", pr=60, author="a", cells=1,
                                       merged_at="2026-12-21T00:00:00Z", ci_run=1)])
            self.assertEqual(note.read_bytes(), b"---\nModel: Legacy\n---\n")

    def test_table_shows_effort_only_when_present(self):
        self.assertNotIn("effort", board.table([self.record]))
        self.assertIn("effort high", board.table([dict(self.record, effort="high")]))

    def test_board_check_unchanged(self):
        records = board.validate_board(board.load(board.BOARD), check_git=False)
        self.assertIn(board.block(records), (ROOT / "LEADERBOARD.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
