from __future__ import annotations
import re
import traceback
from src.cartograph.agent.runner import AgentRunner
from src.cartograph.agent.budget import (
    UsageLimitReached, ResumeState, JsonResumeStore, parse_reset_time,
)
from src.cartograph.prompts import WIKI_SYSTEM_PROMPT, page_question
from src.cartograph.wiki.planner import WikiPage
from src.cartograph.wiki.pages_helpers import (
    GeneratedPage,
    WikiGenerationResult,
    from_payload,
    is_real_list,
    split_items,
    strip_leading_title,
    to_payload,
)

__all__ = [
    "GeneratedPage", "WikiGenerationResult", "generate_all", "generate_page",
    "repair_page_links", "strip_dashes", "unpack_colon_lists",
]

OPERATION_NAME = "wiki_generation"


_DASH_RUN = re.compile(r"\s*[—–]\s*")
_CODE_SPAN = re.compile(r"(```.*?```|`[^`\n]*`)", re.DOTALL)

# Colon then 3+ comma-separated items then a full stop, anchored to a line.
_COLON_LIST = re.compile(
    r"(?P<lead>[^\n:]+?):[ \t]+"
    r"(?P<items>[^,:\n]+(?:,[ \t]*[^,:\n]+){2,})"
    r"(?P<end>\.)(?=\s|$)"
)


def unpack_colon_lists(text: str) -> str:
    masked = _CODE_SPAN.sub(lambda m: "\x00" * len(m.group(0)), text)
    out, last = [], 0

    for match in _COLON_LIST.finditer(masked):
        line_start = masked.rfind("\n", 0, match.start()) + 1
        line = masked[line_start:match.start()].lstrip()
        if line.startswith(("|", "#", ">", "-", "*", "Sources:", "**Sources:")) \
                or re.match(r"^\d+[.)]", line):
            continue
        items = split_items(match.group("items"))
        if len(items) < 3 or not is_real_list(items):
            continue
        lead = text[match.start():match.start() + len(match.group("lead"))].strip()
        out.append(text[last:match.start()])
        out.append(lead + ":\n\n" + "\n".join(f"- {i}" for i in items) + "\n")
        last = match.end()

    out.append(text[last:])
    return "".join(out)


def strip_dashes(text: str) -> str:
    # Mask code first so a dash inside a code span is never touched.
    masked = _CODE_SPAN.sub(lambda m: "\x00" * len(m.group(0)), text)

    out, last = [], 0
    for match in _DASH_RUN.finditer(masked):
        out.append(text[last:match.start()])
        out.append(", ")
        last = match.end()
    out.append(text[last:])
    return "".join(out)


def repair_page_links(text: str, titles: list[str]) -> str:
    # Rewrites a bare <Page Title> into a real link only when it exactly
    # matches a known title, so markdown stops silently swallowing it.
    if not titles:
        return text

    masked = _CODE_SPAN.sub(lambda m: "\x00" * len(m.group(0)), text)
    by_title = {t: f"[{t}](<{t}>)" for t in titles}
    pattern = re.compile(
        r"(?<!\]\()<(" + "|".join(re.escape(t) for t in sorted(titles, key=len, reverse=True)) + r")>"
    )

    out, last = [], 0
    for match in pattern.finditer(masked):
        if "\x00" in masked[match.start():match.end()]:
            continue
        out.append(text[last:match.start()])
        out.append(by_title[match.group(1)])
        last = match.end()
    out.append(text[last:])
    return "".join(out)


def generate_page(page: WikiPage, runner: AgentRunner,
                  siblings: list[str] | None = None) -> GeneratedPage:
    answer = runner.ask(page_question(page, siblings), system_prompt=WIKI_SYSTEM_PROMPT)
    # unpack_colon_lists() is deliberately not applied here — it corrupted a
    # real page once (bullets injected mid-table) and has no safe fallback.
    body = strip_dashes(strip_leading_title(answer.text, page.title))
    body = repair_page_links(body, siblings or [])
    return GeneratedPage(
        title=page.title,
        parent=page.parent,
        markdown=f"# {page.title}\n\n{body}",
        citations=answer.citations,
        grounded=answer.grounded,
    )


def generate_all(pages: list[WikiPage], runner: AgentRunner,
                 max_pages: int | None = None,
                 resume: bool = True,
                 checkpoint=None) -> WikiGenerationResult:
    # Per-repo checkpoint; a global fallback is fine only for a one-repo script.
    checkpoint = checkpoint or JsonResumeStore(OPERATION_NAME)
    state = checkpoint.load() if resume else None
    if state is None:
        state = ResumeState(operation=OPERATION_NAME, total_steps=len(pages))
    else:
        state.paused_reason = None
        state.resume_after = None
        state.total_steps = len(pages)

    done = set(state.completed_steps)
    ordered = sorted(pages, key=lambda p: p.parent is not None)
    remaining = [p for p in ordered if p.title not in done]
    if max_pages is not None:
        remaining = remaining[:max_pages]

    # Restore only titles still in this plan, or a stale/foreign checkpoint
    # could inject pages that were never actually planned.
    planned_titles = {p.title for p in pages}
    results: list[GeneratedPage] = [
        from_payload(state.step_outputs[title])
        for title in state.completed_steps
        if title in state.step_outputs and title in planned_titles
    ]
    failed: list[str] = []
    sibling_titles = [p.title for p in pages]

    for page in remaining:
        try:
            generated = generate_page(page, runner, siblings=sibling_titles)
            results.append(generated)
        except UsageLimitReached as e:
            state.paused_reason = "usage_limit"
            reset_at = e.reset_at or parse_reset_time(str(e))
            state.resume_after = reset_at.isoformat() if reset_at else None
            checkpoint.save(state)
            order = {p.title: i for i, p in enumerate(ordered)}
            results.sort(key=lambda g: order.get(g.title, len(order)))
            return WikiGenerationResult(
                pages=results, paused=True,
                resume_after=state.resume_after, failed_titles=failed,
            )
        except Exception as e:
            print(f"⚠️  wiki page {page.title!r} failed: {type(e).__name__}: {e}")
            traceback.print_exc()
            failed.append(page.title)
            continue

        state.completed_steps.append(page.title)
        state.step_outputs[page.title] = to_payload(generated)
        checkpoint.save(state)

    order = {p.title: i for i, p in enumerate(ordered)}
    results.sort(key=lambda g: order.get(g.title, len(order)))

    # `failed` must not count toward "done", or an all-failed run would wipe
    # a good earlier checkpoint and leave nothing left to resume from.
    if not failed and len(state.completed_steps) >= len(pages):
        checkpoint.clear()

    return WikiGenerationResult(pages=results, paused=False, failed_titles=failed)
