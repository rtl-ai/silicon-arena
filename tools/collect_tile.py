"""Pull exactly one new tile.json out of a pull request. Reads git blobs; executes nothing.

A Tile-001 pull request adds one file, tile/entries/<name>/tile.json, and nothing else.
The judge and boards that score it always come from the trusted base checkout.
"""
import argparse
from pathlib import Path
import re
import subprocess

import tile_judge

PATH = re.compile(r"tile/entries/([A-Za-z0-9][A-Za-z0-9_-]{0,79})/tile\.json")


def design(data):
    """The entry without its credit lines, for spotting copies."""
    entry = tile_judge.parse(data)
    if isinstance(entry, dict):
        entry.pop("credit", None)
    return entry


def check(head, base, cwd=None):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=cwd, timeout=30)

    if not (re.fullmatch("[0-9a-f]{40}", head) and re.fullmatch("[0-9a-f]{40}", base)):
        raise SystemExit("exact 40-character commits required")
    merge_base = git("merge-base", base, head).decode().strip()
    raw = git("diff", "--name-status", "--no-renames", "-z", merge_base, head).split(b"\0")
    if len(raw) != 3 or raw[2] != b"" or raw[0] != b"A":
        raise SystemExit("a Tile-001 pull request adds exactly one file: tile/entries/<name>/tile.json")
    path = raw[1].decode("ascii", "replace")
    if not PATH.fullmatch(path):
        raise SystemExit("the one new file must be tile/entries/<name>/tile.json")
    if git("ls-tree", "-z", base, "--", path):
        raise SystemExit("that entry already exists on main; pick a new name")
    kind = git("ls-tree", "-z", head, "--", path).decode("ascii").rstrip("\0")
    if not re.fullmatch(r"100644 blob [0-9a-f]{40}\t" + re.escape(path), kind):
        raise SystemExit("tile.json must be a regular file")
    size = int(git("cat-file", "-s", head + ":" + path))
    if not 0 < size <= tile_judge.MAX_BYTES:
        raise SystemExit("tile.json must be 1 to %d bytes" % tile_judge.MAX_BYTES)
    data = git("cat-file", "blob", head + ":" + path)
    try:
        new = design(data)
    except tile_judge.Reject as exc:
        raise SystemExit("rejected: " + str(exc))
    known = git("ls-tree", "-r", "-z", "--name-only", base, "--", "tile/entries", "tile/baselines")
    for other in known.decode("ascii", "replace").split("\0"):
        if other.endswith(".json") and design(git("cat-file", "blob", base + ":" + other)) == new:
            raise SystemExit("this design is already on main as " + other)
    return path, data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--head", required=True)
    p.add_argument("--base", required=True)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args()
    path, data = check(a.head, a.base)
    a.out.write_bytes(data)
    print("Collected %s (%d bytes). Nothing from the pull request was executed." % (path, len(data)))


if __name__ == "__main__":
    main()
