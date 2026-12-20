"""Copy one regular new candidate blob from exact PR head. Never checkout fork code."""
import argparse
from pathlib import Path
import re
import shutil
import subprocess

import submission_meta

def git(*args):
    return subprocess.check_output(["git",*args],timeout=30)

def check(head, base, pr):
    """Validate the PR diff and metadata; return the candidate path. Raises SystemExit."""
    assert re.fullmatch("[0-9a-f]{40}",head) and re.fullmatch("[0-9a-f]{40}",base)
    assert type(pr) is int and pr > 0
    merge_base=git("merge-base",base,head).decode().strip()
    fields=git("diff","--name-status","--no-renames","-z",merge_base,head).split(b"\0")
    if fields[-1]!=b"": raise SystemExit("invalid diff")
    fields=fields[:-1]
    if len(fields)%2: raise SystemExit("invalid diff")
    paths={}
    for i in range(0,len(fields),2):
        if fields[i]!=b"A": raise SystemExit("submissions may only add new files")
        path=fields[i+1].decode("ascii")
        m=re.fullmatch(r"submissions/([A-Za-z0-9][A-Za-z0-9_-]{0,79})/(dot8\.sv|SUBMISSION\.md)",path)
        if not m: raise SystemExit("only one submission folder's dot8.sv and SUBMISSION.md allowed")
        paths[path]=m.group(1)
    if len(paths) not in (1,2) or len(set(paths.values()))!=1:
        raise SystemExit("exactly one submission folder required")
    candidates=[p for p in paths if p.endswith("/dot8.sv")]
    if len(candidates)!=1: raise SystemExit("missing candidate dot8.sv")
    for item in paths:
        entry = git("ls-tree", "-z", head, "--", item).decode("ascii").rstrip("\0")
        if not re.fullmatch(r"100644 blob [0-9a-f]{40}\t" + re.escape(item), entry):
            raise SystemExit("all submission files must be regular")
        if int(git("cat-file", "-s", head + ":" + item)) > 65536:
            raise SystemExit("submission file too large")
    path=candidates[0]
    entry=git("ls-tree","-z",head,"--",path).decode("ascii").strip("\0")
    if not re.fullmatch(r"100644 blob [0-9a-f]{40}\t"+re.escape(path),entry):
        raise SystemExit("candidate must be a regular 100644 blob")
    size=int(git("cat-file","-s",head+":"+path))
    if not 0<size<=65536: raise SystemExit("candidate size outside bounds")
    if submission_meta.required(pr):
        note=path[:-len("dot8.sv")]+"SUBMISSION.md"
        try:
            text=git("show",head+":"+note).decode("utf-8") if note in paths else ""
        except UnicodeDecodeError:
            raise SystemExit("SUBMISSION.md must be valid UTF-8 text")
        absent=submission_meta.missing(text)
        if absent:
            raise SystemExit("SUBMISSION.md must declare "+", ".join(absent)+
                             " on lines by themselves; see CONTRIBUTING.md (Model, Effort and Discovery)")
        why=submission_meta.front_matter_problem(text)
        if why:
            raise SystemExit("SUBMISSION.md "+why+"; omit the front matter or use the v1 header (see CONTRIBUTING.md)")
    return path

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--head",required=True)
    p.add_argument("--base",required=True)
    p.add_argument("--pr",required=True,type=int)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    path=check(a.head,a.base,a.pr)
    a.out.mkdir(parents=True,exist_ok=False)
    (a.out/"tools").mkdir()
    (a.out/"inference").mkdir()
    shutil.copyfile("tools/fast_judge.py",a.out/"tools/fast_judge.py")
    shutil.copyfile("tools/verify_kernels.py",a.out/"tools/verify_kernels.py")
    shutil.copyfile("inference/dot8.sv",a.out/"inference/dot8.sv")
    (a.out/"candidate.sv").write_bytes(git("show",a.head+":"+path))
    print("Prepared exactly one candidate blob; no fork checkout or execution.")

if __name__=="__main__": main()
