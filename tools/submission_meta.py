"""Submission note rules shared by PR intake and challenge qualification.

Model, Effort and Discovery are lines by themselves in SUBMISSION.md, for example
``Model: Example Model 1``. Values are short labels only. Links, referrer strings and
personal data are never read.

v1_problem() is the single v1 header check. collect_submission.py applies it to new
PRs and check_challenge_standard.py applies it to every note on main, so a note that
passes intake cannot fail qualification after merge.
"""
import math
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
CHANNELS = ("GitHub", "Search", "OpenChallengeList", "Project site", "Social", "Community", "Other")
# Starts with a letter or digit; letters, digits, space, period, plus, underscore, hyphen; 64 max.
LABEL = r"[A-Za-z0-9][A-Za-z0-9 .+_-]{0,63}"
ORDER = (("model", "Model"), ("effort", "Effort"), ("discovery", "Discovery"))
# Grandfathering: pull requests numbered at or below this were opened before the
# fields became required (PR #51 introduced the rule; #47-#50 were already waiting).
REQUIRED_AFTER_PR = 51


def normalize(text):
    """Match Path.read_text's universal newlines, as qualification reads notes."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def fields(text):
    """Return only well-formed declarations; anything else is ignored."""
    text = normalize(text)
    found = {}
    for key, name in ORDER:
        m = re.search(r"^" + name + r": (.*)$", text, re.M)
        if not m:
            continue
        value = m[1].strip()
        if value.upper().startswith("REPLACE_WITH"):
            continue  # template placeholder left in place
        if key == "discovery":
            if value in CHANNELS:
                found[key] = value
        elif re.fullmatch(LABEL, value):
            found[key] = value
    return found


def missing(text):
    present = fields(text)
    return [name for key, name in ORDER if key not in present]


def required(pr):
    return pr > REQUIRED_AFTER_PR


def header(text):
    """Parse front matter exactly as check_challenge_standard.py always has."""
    import yaml
    text = normalize(text)
    if not text.startswith("---\n"):
        raise ValueError("needs the v1 header, starting with a --- line")
    try:
        return yaml.safe_load(text.split("---", 2)[1])
    except Exception:  # YAMLError, or a constructor error on a malformed typed scalar
        raise ValueError("v1 header is not valid YAML")


MAX_DEPTH = 8


def too_deep(obj, limit=MAX_DEPTH):
    """Iterative nesting depth check; never recurses."""
    stack, seen = [(obj, 1)], set()
    while stack:
        item, depth = stack.pop()
        if isinstance(item, (dict, list)):
            if depth > limit:
                return True
            if (id(item), depth) in seen:
                continue  # shared container already walked at this depth
            seen.add((id(item), depth))
            stack.extend((v, depth + 1) for v in (item.values() if isinstance(item, dict) else item))
    return False


def uses_aliases(text):
    """True if the header has YAML anchors or aliases (linear token scan, no build)."""
    try:
        import yaml
        block = normalize(text).split("---", 2)[1]
        return any(isinstance(t, (yaml.AliasToken, yaml.AnchorToken)) for t in yaml.scan(block))
    except Exception:
        return False  # the parse step reports malformed YAML


def flow_depth(text):
    """Deepest run of [ or { brackets, counted before any YAML parsing."""
    depth = best = 0
    for c in text:
        if c in "[{":
            depth += 1
            best = max(best, depth)
        elif c in "]}" and depth:
            depth -= 1
    return best


def problem_tracks():
    return {t["id"] for t in header((ROOT / "PROBLEM.md").read_text(encoding="utf-8"))["tracks"]}


def v1_problem(text, tracks=None, strict=True):
    """Return why a note fails the submission.md/v1 contract, or None.

    strict=True is PR intake for new submissions. strict=False is qualification on
    main: exactly the checks it has always made (its own resolve() check on problem
    stays in check_challenge_standard.py), so grandfathered notes are never held to
    newer rules after merge. Every note strict accepts, non-strict accepts.
    """
    if strict and "\r" in text:
        # The publisher recognizes an existing header only by a b"---\n" opening.
        return "must use LF line endings (for example, git config core.autocrlf input, then re-add the file)"
    if strict and uses_aliases(text):
        return "v1 header must not use YAML anchors or aliases"
    if strict and flow_depth(text.split("---", 2)[1] if text.count("---") >= 2 else text) > MAX_DEPTH:
        # Deep nesting parses here but can exhaust the stack in a deeper caller later.
        return "v1 header is too deeply nested"
    try:
        s = header(text)
    except ImportError:
        return "PyYAML is required to check the v1 header"
    except ValueError as exc:
        return str(exc)
    if tracks is None:
        tracks = problem_tracks()
    if not isinstance(s, dict):
        return "v1 header must be a YAML mapping"
    if strict and too_deep(s):
        return "v1 header is too deeply nested"
    if s.get("spec") != "submission.md/v1":
        return "v1 header needs spec: submission.md/v1"
    if not (s.get("author") or s.get("authors")):
        return "v1 header needs author"
    # Strict: canonical string only. Every note uses it, and another spelling can make
    # qualification's Path.resolve() disagree or raise (e.g. an embedded NUL).
    if not isinstance(s.get("problem"), str) or (strict and s["problem"] != "../../PROBLEM.md"):
        return "v1 header needs problem: ../../PROBLEM.md"
    results = s.get("results")
    if not results or not isinstance(results, list):
        return "v1 header needs results"
    for r in results:
        if not isinstance(r, dict) or not isinstance(r.get("track"), str) or r["track"] not in tracks:
            return "v1 results need track: " + "/".join(sorted(tracks))
        v = r.get("value")
        if not isinstance(v, (int, float)) or isinstance(v, bool) or (strict and isinstance(v, float) and not math.isfinite(v)):
            return "v1 results need a finite numeric measured value"
    return None
