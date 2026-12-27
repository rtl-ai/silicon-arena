"""Check immutable upstream gitlinks and exact accepted arithmetic source."""
import hashlib
import json
from pathlib import Path
import subprocess
import configparser

ROOT = Path(__file__).resolve().parents[1]


def main():
    lock = json.loads((ROOT/"manufacturing/upstream-lock.json").read_text())
    modules = configparser.ConfigParser()
    modules.read(ROOT/".gitmodules")
    for r in lock["submodules"]:
        section = modules['submodule "{}"'.format(r["path"])]
        if section["path"] != r["path"] or section["url"] != r["repository"]:
            raise ValueError("submodule metadata mismatch: "+r["path"])
        line = subprocess.check_output(["git","ls-files","-s","--",r["path"]],cwd=ROOT,text=True).strip()
        if line != "160000 "+r["sha"]+" 0\t"+r["path"]:
            raise ValueError("gitlink pin mismatch: "+r["path"])
    r = lock["dot8"]
    source = (ROOT/r["source"]).read_bytes()
    if source != (ROOT/r["copy"]).read_bytes() or hashlib.sha256(source).hexdigest() != r["sha256"]:
        raise ValueError("accepted RTL copy differs")
    print("A0 source hash and all upstream gitlinks match")


if __name__ == "__main__":
    main()
