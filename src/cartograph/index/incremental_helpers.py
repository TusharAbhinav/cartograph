# src/cartograph/index/incremental_helpers.py
# Parsing for `git diff --name-status` output, used only by
# incremental.py's compute_changeset().

from __future__ import annotations


def parse_diff_status(diff_output: str) -> tuple[set[str], set[str]]:
    changed: set[str] = set()
    deleted: set[str] = set()
    for line in diff_output.splitlines():
        if not line.strip():
            continue
        status, *paths = line.split("\t")
        status = status[0]  # collapse "R100" -> "R", etc.
        if status == "D":
            deleted.add(paths[0])
        elif status == "R":
            old, new = paths
            deleted.add(old)
            changed.add(new)
        else:  # A, M, C, T, ...
            changed.add(paths[-1])
    return changed, deleted
