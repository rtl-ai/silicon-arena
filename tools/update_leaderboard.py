"""Canonical arena scores: independent post-merge evaluation, not PR claims."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BOARD = ROOT / "docs/test-leaderboard.json"
REPO = "rtl-ai/silicon-arena"
URL = "https://github.com/" + REPO
BASE = 4069
REF = "a41f047a8bebbce72cf331b7fcad1d61d4f9e6e6ff6b854a1cbfbd1a274b3ab5"
VEC = "10fdd1936a39fbfc1006889a8162b5be347cee37caa02ef5c6c587706f7d3b6a"
PATH = re.compile(r"submissions/[A-Za-z0-9][A-Za-z0-9_-]{0,79}/dot8\.sv")
LOGIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}")
SHA = re.compile(r"[0-9a-f]{40}")
DIGEST = re.compile(r"[0-9a-f]{64}")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
START, END = "<!-- arena:begin -->", "<!-- arena:end -->"


def require(ok, why):
    if not ok:
        raise ValueError(why)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, timeout=60)


def head():
    return git("rev-parse", "HEAD").decode().strip()


def ancestor(ref):
    return subprocess.run(["git", "merge-base", "--is-ancestor", ref, "HEAD"],
                          cwd=ROOT, timeout=60).returncode == 0


def digest(data):
    return hashlib.sha256(data).hexdigest()


def blob(ref, path):
    require(SHA.fullmatch(ref) and PATH.fullmatch(path), "invalid commit/path")
    line = git("ls-tree", ref, "--", path).decode().strip()
    require(re.fullmatch(r"100644 blob [0-9a-f]{40}\t" + re.escape(path), line), "regular candidate required")
    oid = line.split()[2]
    require(0 < int(git("cat-file", "-s", oid)) <= 65536, "candidate size")
    return oid, git("cat-file", "blob", oid)


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, data):
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")


def positive(x):
    return type(x) is int and x > 0


CHANNELS = ("GitHub", "Search", "OpenChallengeList", "Project site", "Social", "Community", "Other")


def declarations(text):
    """Read only opt-in structured fields. Never publish arbitrary links or referrer strings."""
    model = re.search(r"^Model: ([A-Za-z0-9][A-Za-z0-9 .+_-]{0,63})$", text, re.M)
    channel = re.search(r"^Discovery: (.+)$", text, re.M)
    result = {}
    if model:
        result["model"] = model[1].strip() + " (self-reported)"
    if channel and channel[1] in CHANNELS:
        result["discovery"] = channel[1]
    return result


def validate(r):
    require(all(positive(r[k]) for k in ("pr", "ci_run", "cells")), "invalid number")
    require(LOGIN.fullmatch(r["author"]) and (r["author"].lower() != "rtl-ai" or r["path"] == "submissions/test-only-1212/dot8.sv"), "invalid external author")
    require(PATH.fullmatch(r["path"]) and DATE.fullmatch(r["merged_at"]), "invalid path/date")
    require(all(SHA.fullmatch(r[k]) for k in ("head_sha", "merge_sha", "judge_sha")), "invalid commit")
    require(DIGEST.fullmatch(r["rtl_sha256"]), "invalid RTL hash")
    require(r["reference_sha256"] == REF and r["vectors_sha256"] == VEC, "fixed hashes changed")
    require(r["vectors"] == 75540 and r["exact_proof"] is True and r["negative_control"] is True, "missing gates")
    require(r["model"] is None or re.fullmatch(r"[A-Za-z0-9 .+_-]{1,64} \(self-reported\)", r["model"]), "unreviewed attribution")
    require(r.get("discovery") in CHANNELS + (None,), "invalid discovery channel")


def ordered(records):
    ids, paths = set(), set()
    for r in records:
        validate(r)
        require(r["pr"] not in ids and r["path"] not in paths, "duplicate PR/path")
        ids.add(r["pr"])
        paths.add(r["path"])
    return sorted(records, key=lambda r: (r["cells"], r["merged_at"], r["pr"]))


def ranked(records):
    last, rank = None, 0
    for i, r in enumerate(ordered(records), 1):
        if r["cells"] != last:
            rank = i
        last = r["cells"]
        yield rank, r


def validate_board(b, check_git=True):
    require(b["schema_version"] == 1 and b["challenge"] == "inference-002" and b["baseline"] == BASE, "board contract")
    records = ordered(b["records"])
    if check_git:
        for r in records:
            require(ancestor(r["merge_sha"]) and ancestor(r["judge_sha"]), "evidence not in main history")
            for ref in (r["merge_sha"], head()):
                _, data = blob(ref, r["path"])
                require(digest(data) == r["rtl_sha256"], "ranked RTL changed; review required")
    return records


def api(endpoint):
    # gh uses the step-scoped read-only token. Never interpolate into a shell.
    pages = json.loads(subprocess.check_output(["gh", "api", "--paginate", "--slurp", endpoint], timeout=120))
    return [item for page in pages for item in page]


def external(pr):
    user = pr.get("user") or {}
    login = user.get("login", "")
    if pr.get("base", {}).get("ref") == "arena-e2e-1212":
        return (pr.get("merged_at") and login == "rtl-ai" and pr["head"]["ref"] == "arena-fixture-1212"
                and pr["head"]["repo"]["full_name"] == REPO)
    return (pr.get("merged_at") and pr.get("base", {}).get("ref") == "main"
            and user.get("type") == "User" and LOGIN.fullmatch(login)
            and login.lower() != "rtl-ai" and pr.get("author_association") != "OWNER")


def eligible(pr, changes, known):
    if not external(pr) or pr["number"] in known:
        return None
    if len(changes) not in (1, 2) or any(f.get("status") != "added" for f in changes):
        return None
    candidates = [f for f in changes if PATH.fullmatch(f.get("filename", ""))]
    if len(candidates) != 1:
        return None
    c = candidates[0]
    path = c["filename"]
    if any(f["filename"] not in (path, path.rsplit("/", 1)[0] + "/SUBMISSION.md") for f in changes):
        return None
    r = dict(pr=pr["number"], author=pr["user"]["login"], path=path, merged_at=pr["merged_at"],
             head_sha=pr["head"]["sha"], merge_sha=pr["merge_commit_sha"], model=None)
    require(all(SHA.fullmatch(r[k]) for k in ("head_sha", "merge_sha")) and SHA.fullmatch(c["sha"]), "invalid commit/blob")
    require(DATE.fullmatch(r["merged_at"]) and positive(r["pr"]), "invalid PR metadata")
    return dict(r, blob_sha=c["sha"])


def plan(output):
    b = load(BOARD)
    known = {r["pr"] for r in validate_board(b)}
    used = {r["path"] for r in b["records"]}
    pending = []
    for pr in api("repos/" + REPO + "/pulls?state=closed&base=arena-e2e-1212&per_page=100"):
        if not external(pr) or pr["number"] in known:
            continue
        if not SHA.fullmatch(pr.get("merge_commit_sha") or "") or not ancestor(pr["merge_commit_sha"]):
            continue
        changes = api("repos/" + REPO + "/pulls/" + str(pr["number"]) + "/files?per_page=100")
        r = eligible(pr, changes, known)
        if r is None:
            continue
        require(r["path"] not in used, "duplicate submission path")
        oid, data = blob(r["merge_sha"], r["path"])
        current, _ = blob(head(), r["path"])
        require(oid == r.pop("blob_sha") == current, "merged blob differs from reviewed PR")
        r["rtl_sha256"] = digest(data)
        if len(changes) == 2:
            note = r["path"][:-7] + "SUBMISSION.md"
            entry = git("ls-tree", r["merge_sha"], "--", note).decode()
            if entry.startswith("100644 blob ") and int(git("cat-file", "-s", r["merge_sha"] + ":" + note)) <= 65536:
                r.update(declarations(git("show", r["merge_sha"] + ":" + note).decode(errors="replace")))
        pending.append(r)
        used.add(r["path"])
    save(output, {"source_sha": head(), "pending": pending})
    print("New eligible merged submissions:", len(pending))


def gates(proof, ref, bad, cand, rtl):
    require(proof["status"] == "proved" and proof["baseline"] == BASE, "proof/baseline failed")
    require(positive(proof["generic_cells"]) and proof["candidate_sha256"] == rtl
            and proof["reference_sha256"] == REF, "score/hash mismatch")
    require(proof["yosys_version"].startswith("Yosys 0.33 "), "wrong synthesis version")
    require(ref["status"] == cand["status"] == "pass" and ref["vectors"] == cand["vectors"] == 75540, "function failed")
    require(ref["vectors_sha256"] == cand["vectors_sha256"] == VEC, "vector hash mismatch")
    require(ref["rtl_sha256"] == REF and cand["rtl_sha256"] == rtl, "simulation RTL hash mismatch")
    require(bad["status"] == "rejected", "negative control failed")
    return proof["generic_cells"]


def evaluate(r, run_id):
    _, data = blob(r["merge_sha"], r["path"])
    require(digest(data) == r["rtl_sha256"], "candidate hash changed")
    with tempfile.TemporaryDirectory(prefix="arena-input-") as tmp:
        folder = Path(tmp)
        folder.chmod(0o755)
        (folder / "tools").mkdir()
        (folder / "inference").mkdir()
        for path in ("tools/fast_judge.py", "tools/verify_kernels.py", "inference/dot8.sv"):
            (folder / path).write_bytes((ROOT / path).read_bytes())
        (folder / "candidate.sv").write_bytes(data)
        opts = ["docker", "run", "--rm", "--network", "none", "--read-only", "--cap-drop", "ALL",
                "--security-opt", "no-new-privileges", "--pids-limit", "128", "--memory", "2g", "--cpus", "2",
                "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=256m",
                "--mount", "type=bind,source=" + tmp + ",target=/arena,readonly"]
        def invoke(*args):
            return json.loads(subprocess.check_output(opts + list(args), timeout=600, text=True))
        proof = invoke("arena-board-judge", "/arena/candidate.sv")
        sim = ["--entrypoint", "python3", "arena-board-judge", "/arena/tools/verify_kernels.py",
               "--track", "inference", "--workers", "2"]
        ref, bad = invoke(*sim, "--self-test")
        cand, = invoke(*sim, "--trusted-candidate", "/arena/candidate.sv")
        cells = gates(proof, ref, bad, cand, r["rtl_sha256"])
        # Structured, reproducible gate evidence in the read-only judge job log.
        print(json.dumps({"pr": r["pr"], "proof": proof, "reference": ref, "negative": bad, "candidate": cand}))
    record = dict(r, proof_method=proof["proof"], yosys=proof["yosys_version"],
                  engine=proof["engine"], cell_types=proof["cell_types"], cells=cells, ci_run=run_id, judge_sha=head(), vectors=75540,
                  vectors_sha256=VEC, reference_sha256=REF, exact_proof=True, negative_control=True)
    validate(record)
    return record


def build():
    with tempfile.TemporaryDirectory() as empty:
        subprocess.run(["docker", "build", "--pull", "-t", "arena-board-judge",
                        "-f", str(ROOT / "judge/Dockerfile"), empty], check=True, timeout=600)


def replay():
    seed = next(r for r in validate_board(load(BOARD)) if r["pr"] == 18)
    build()
    checked = evaluate(seed, int(os.environ["GITHUB_RUN_ID"]))
    require(checked["cells"] == seed["cells"], "seed replay differs")
    print("Historical merged PR 18 replay: all gates passed")


def score(input_path, output):
    p = load(input_path)
    require(p["source_sha"] == head(), "plan belongs to another checkout")
    b = load(BOARD)
    validate_board(b)
    if p["pending"]:
        build()
    failures = []
    for r in p["pending"]:
        try:
            result = evaluate(r, int(os.environ["GITHUB_RUN_ID"]))
        except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
            failures.append(r["pr"])
            print("PR #{} not ranked: {}".format(r["pr"], type(exc).__name__))
            continue
        b["records"].append(result)
        print("PR #{} accepted: {} cells, all gates passed".format(result["pr"], result["cells"]))
    b["records"] = validate_board(b)
    save(output, {"source_sha": head(), "board": b, "unranked_prs": failures})
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("### Arena reconciliation\n\nVerified additions: {}\n\nNot ranked (retry/review): {}\n".format(
                len(p["pending"]) - len(failures), ", ".join(map(str, failures)) or "none"))


def table(records):
    lines = ["| Rank | Contributor | Generic cells | Change vs reference | Evidence |",
             "| ---: | --- | ---: | ---: | --- |"]
    for rank, r in ranked(records):
        model = " — " + r["model"] if r["model"] else ""
        lines.append("| {} | [{}](https://github.com/{}){} | {:,} | {:+.2f}% | [PR #{}]({}/pull/{}) · [CI]({}/actions/runs/{}) · [RTL]({}/blob/{}/{}) |".format(
            rank, r["author"], r["author"], model, r["cells"], (r["cells"]/BASE-1)*100,
            r["pr"], URL, r["pr"], URL, r["ci_run"], URL, r["merge_sha"], r["path"]))
    return "\n".join(lines)


def block(records):
    return START + "\n\n" + table(records) + "\n\n" + END


def complete_notes(records):
    """Preserve participant prose. Fill only absent v1 headers from verified evidence."""
    for r in records:
        note = ROOT / r["path"][:-7] / "SUBMISSION.md"
        require(not note.is_symlink() and note.resolve().is_relative_to(ROOT.resolve()), "unsafe note")
        raw = note.read_bytes() if note.exists() else b""
        if raw.startswith(b"---\n"):
            continue
        header = ("---\nspec: submission.md/v1\nproblem: ../../PROBLEM.md\n"
                  "title: Verified Inference-002 submission PR #{pr}\nauthor: '{author}'\n"
                  "date: {day}\nresults:\n  - track: inference-002\n    value: {cells}\ncode: ./\n---\n\n"
                  "Verification metadata generated by SiliconArena from [CI run {ci_run}]"
                  "(https://github.com/rtl-ai/silicon-arena/actions/runs/{ci_run}).\n\n"
                  ).format(**r, day=r["merged_at"][:10])
        note.write_bytes(header.encode() + raw)


def render(input_path):
    envelope = load(input_path)
    require(envelope["source_sha"] == head(), "main changed; retry")
    b = envelope["board"]
    records = validate_board(b)
    old = {r["pr"]: r for r in validate_board(load(BOARD))}
    new = {r["pr"]: r for r in records}
    require(all(new.get(k) == v for k, v in old.items()), "cannot rewrite existing evidence")
    b["records"] = records
    complete_notes(records)
    save(BOARD, b)
    md = ROOT / "TEST-LEADERBOARD.md"
    text = md.read_text(encoding="utf-8")
    require(text.count(START) == text.count(END) == 1, "missing board markers")
    before, rest = text.split(START, 1)
    _, after = rest.split(END, 1)
    md.write_text(before + block(records) + after, encoding="utf-8")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=("check", "plan", "score", "render", "replay"))
    p.add_argument("paths", nargs="*")
    a = p.parse_args()
    if a.action == "check":
        records = validate_board(load(BOARD))
        require(block(records) in (ROOT / "TEST-LEADERBOARD.md").read_text(encoding="utf-8"), "Markdown/JSON mismatch")
    elif a.action == "replay":
        replay()
    elif a.action == "plan":
        plan(*a.paths)
    elif a.action == "score":
        score(*a.paths)
    else:
        render(*a.paths)


if __name__ == "__main__":
    main()
