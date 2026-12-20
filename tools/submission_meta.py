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
