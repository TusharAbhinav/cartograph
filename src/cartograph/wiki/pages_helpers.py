# src/cartograph/wiki/pages_helpers.py
# Result dataclasses, checkpoint (de)serialization, and small text helpers
# used only by pages.py.

from __future__ import annotations
import re
from dataclasses import dataclass, field

from src.cartograph.models import Citation

_RELATIVE = re.compile(r"^(?:which|that|who|whose|where)\b", re.IGNORECASE)


@dataclass
class GeneratedPage:
    title: str
    parent: str | None
    markdown: str
    citations: list[Citation] = field(default_factory=list)
    grounded: bool = True


@dataclass
class WikiGenerationResult:
    pages: list[GeneratedPage] = field(default_factory=list)
    paused: bool = False
    resume_after: str | None = None
    failed_titles: list[str] = field(default_factory=list)


def to_payload(page: GeneratedPage) -> dict:
    return {
        "title": page.title,
        "parent": page.parent,
        "markdown": page.markdown,
        "grounded": page.grounded,
        "citations": [c.model_dump() for c in page.citations],
    }


def from_payload(payload: dict) -> GeneratedPage:
    return GeneratedPage(
        title=payload["title"],
        parent=payload.get("parent"),
        markdown=payload.get("markdown", ""),
        citations=[Citation(**c) for c in payload.get("citations", [])],
        grounded=payload.get("grounded", True),
    )


def strip_leading_title(text: str, title: str) -> str:
    # We prepend "# {title}" ourselves; drop the model's own duplicate heading.
    stripped = text.lstrip()
    first, _, rest = stripped.partition("\n")
    heading = first.lstrip("#").strip()
    if first.startswith("#") and heading.casefold() == title.casefold():
        return rest.lstrip("\n")
    return text


def split_items(items: str) -> list[str]:
    parts = [p.strip() for p in items.split(",") if p.strip()]
    if parts:
        parts[-1] = re.sub(r"^(?:and|or)\s+", "", parts[-1])
    return parts


def is_real_list(items: list[str]) -> bool:
    # A relative-pronoun fragment means the commas belong to a clause, not a list.
    return not any(_RELATIVE.match(item) for item in items)
