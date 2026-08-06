# src/cartograph/orchestrator_helpers.py
# Small predicate used only by Orchestrator._invalidate_wiki().

from __future__ import annotations


def page_is_current(page: dict, changed_files: set[str]) -> bool:
    cited = {c["file_path"] for c in page.get("citations", [])}
    if not cited:
        return False
    return not (cited & changed_files)
