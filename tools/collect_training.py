"""Structural gate for Training-001 pull requests. Reads git blobs only; executes nothing.

Training-001 contributions are proof harnesses and evidence for the fixed reference
training/gradient_accumulator.sv. There is no candidate interface to score yet, so this
check never runs contributor code and never reports a score. It confirms that the PR only
adds bounded text files in one new training/<folder>/ and leaves the reference untouched.
"""
import argparse
import hashlib
import json
import re
import subprocess

PATH = re.compile(r"training/([A-Za-z0-9][A-Za-z0-9_-]{0,79})/[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
MAX_FILES = 16
MAX_BYTES = 65536


def check(head, base, cwd=None):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=cwd, timeout=30)

    if not (re.fullmatch("[0-9a-f]{40}", head) and re.fullmatch("[0-9a-f]{40}", base)):
        raise SystemExit("exact 40-character commits required")
    merge_base = git("merge-base", base, head).decode().strip()
    raw = git("diff", "--name-status", "--no-renames", "-z", merge_base, head).split(b"\0")
    if raw[-1] != b"" or len(raw) % 2 == 0:
        raise SystemExit("invalid diff")
    raw = raw[:-1]
    if not raw:
        raise SystemExit("no training files added")
    folders, files = set(), []
    for i in range(0, len(raw), 2):
        status, path = raw[i], raw[i + 1].decode("ascii", "replace")
        if status != b"A":
            raise SystemExit("Training-001 PRs may only add new files; the reference stays fixed: " + path)
        m = PATH.fullmatch(path)
        if not m:
            raise SystemExit("only files in one new training/<folder>/ are allowed: " + path)
        folders.add(m[1])
        files.append(path)
    if len(folders) != 1 or len(files) > MAX_FILES:
        raise SystemExit("exactly one training folder with at most %d files required" % MAX_FILES)
    folder = "training/" + folders.pop()
    for ref in (base, merge_base):
        if git("ls-tree", "-z", ref, "--", folder):
            raise SystemExit("the training folder must be new; %s already exists" % folder)
    manifest = []
    for path in sorted(files):
        entry = git("ls-tree", "-z", head, "--", path).decode("ascii").rstrip("\0")
        if not re.fullmatch(r"100644 blob [0-9a-f]{40}\t" + re.escape(path), entry):
            raise SystemExit("files must be regular, non-executable blobs: " + path)
        size = int(git("cat-file", "-s", head + ":" + path))
        if not 0 < size <= MAX_BYTES:
            raise SystemExit("file size outside 1..%d bytes: %s" % (MAX_BYTES, path))
        data = git("cat-file", "blob", head + ":" + path)
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            raise SystemExit("files must be UTF-8 text: " + path)
        if any(ord(c) < 32 and c not in "\t\n\r" for c in text):
            raise SystemExit("control characters not allowed: " + path)
        manifest.append({"path": path, "bytes": size, "sha256": hashlib.sha256(data).hexdigest()})
    return {"challenge": "training-001", "status": "structure-ok", "files": manifest,
            "executed": False, "score": None,
            "note": "Contributor files were not executed. No automatic score; maintainer review required."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--head", required=True)
    p.add_argument("--base", required=True)
    a = p.parse_args()
    print(json.dumps(check(a.head, a.base), indent=2))


if __name__ == "__main__":
    main()
