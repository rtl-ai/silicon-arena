"""Check local challenge and submission metadata against the documented v1 contract.
This is a project-side check, not a certification by the external directory.
Requires PyYAML.
"""
import argparse
import json
from pathlib import Path
import yaml

import submission_meta

ROOT = Path(__file__).resolve().parents[1]
def meta(path):
    raw = path.read_text(encoding="utf-8")
    assert raw.startswith("---\n"), str(path)
    return yaml.safe_load(raw.split("---", 2)[1])

def notes(ranked_only):
    if not ranked_only:
        return list((ROOT/"submissions").glob("*/SUBMISSION.md"))
    board = json.loads((ROOT/"docs/leaderboard.json").read_text())
    return [(ROOT/r["path"]).with_name("SUBMISSION.md") for r in board["records"]]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ranked-only", action="store_true",
                        help="Check accepted entries independently of pending candidate notes")
    args = parser.parse_args()
    p = meta(ROOT / "PROBLEM.md")
    assert p["spec"] == "problem.md/v1"
    assert p["name"] and p["submit"]["path"] == "submissions/<handle>/"
    tracks = {x["id"]: x for x in p["tracks"]}
    assert tracks["inference-002"]["baseline"] == 4069
    assert tracks["inference-002"]["direction"] == "minimize"
    assert all(x["metric"] and x["direction"] in ("minimize", "maximize") for x in tracks.values())
    entries = notes(args.ranked_only)
    if not args.ranked_only:
        assert entries, "No actual submissions"
    for entry in entries:
        # Same function the PR intake uses (intake runs it strict), so accepted notes
        # cannot fail here and older notes face no new rule.
        why = submission_meta.v1_problem(entry.read_text(encoding="utf-8"), set(tracks), strict=False)
        assert why is None, "%s: %s" % (entry, why)
        s = meta(entry)
        assert (entry.parent/s["problem"]).resolve() == ROOT/"PROBLEM.md"
    baseline=meta(ROOT/"submissions/rtl-ai-baseline/SUBMISSION.md")
    assert baseline["results"][0]["value"] == 4069
    print("Local PROBLEM.md / SUBMISSION.md v1 structure: PASS")

if __name__ == "__main__":
    main()
