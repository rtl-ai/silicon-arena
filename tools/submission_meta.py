"""Self-reported submission metadata: Model, Effort and Discovery.

Each field is a line by itself in SUBMISSION.md, for example ``Model: Example Model 1``.
Values are short labels only. Links, referrer strings and personal data are never read.
"""
import re

CHANNELS = ("GitHub", "Search", "OpenChallengeList", "Project site", "Social", "Community", "Other")
# Starts with a letter or digit; letters, digits, space, period, plus, underscore, hyphen; 64 max.
LABEL = r"[A-Za-z0-9][A-Za-z0-9 .+_-]{0,63}"
ORDER = (("model", "Model"), ("effort", "Effort"), ("discovery", "Discovery"))
# Grandfathering: pull requests numbered at or below this were opened before the
# fields became required (PR #51 introduced the rule; #47-#50 were already waiting).
REQUIRED_AFTER_PR = 51


def fields(text):
    """Return only well-formed declarations; anything else is ignored."""
    text = text.replace("\r\n", "\n")
    found = {}
    for key, name in ORDER:
        m = re.search(r"^" + name + r": (.*)$", text, re.M)
        if not m:
            continue
        value = m[1].strip()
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


def front_matter_problem(text, tracks=("inference-002",)):
    """Return why optional YAML front matter breaks the v1 contract, or None.

    A note that opens with front matter is published as-is (no generated v1 header),
    so tools/check_challenge_standard.py must accept it. Line-based on purpose: the
    intake runner does not need PyYAML. Absent front matter is fine.
    """
    text = text.replace("\r\n", "\n")
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---\n", 3)
    if end < 0 and text.endswith("\n---"):
        end = len(text) - 4
    if end < 0:
        return "front matter has no closing ---"
    block = text[4:end + 1]
    def line(pattern):
        return re.search(pattern, block, re.M)
    if not line(r"^spec: ['\"]?submission\.md/v1['\"]?[ \t]*$"):
        return "front matter needs spec: submission.md/v1"
    if not line(r"^problem: ['\"]?\.\./\.\./PROBLEM\.md['\"]?[ \t]*$"):
        return "front matter needs problem: ../../PROBLEM.md"
    if not line(r"^authors?: *\S"):
        return "front matter needs author"
    if not line(r"^results: *$"):
        return "front matter needs results"
    found = re.findall(r"^ *- *track: *['\"]?([^'\"\s]+)['\"]?[ \t]*$", block, re.M)
    values = re.findall(r"^ +value: *(\S+)[ \t]*$", block, re.M)
    if not found or any(t not in tracks for t in found):
        return "front matter results need track: " + "/".join(tracks)
    if len(values) != len(found) or any(not re.fullmatch(r"-?\d+(\.\d+)?", v) for v in values):
        return "front matter results need a numeric value per track"
    return None
