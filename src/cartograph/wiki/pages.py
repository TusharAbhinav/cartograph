# src/cartograph/wiki/pages.py
# For each planned page: investigate with the agent, write the page, link
# every claim to real file:line. Checkpoints after every page.

from __future__ import annotations
import re
import traceback
from src.cartograph.wiki.planner import WikiPage
from src.cartograph.agent.runner import AgentRunner
from src.cartograph.agent.budget import (
    UsageLimitReached, ResumeState, JsonResumeStore, parse_reset_time,
)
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
    "page_question", "repair_page_links", "strip_dashes", "unpack_colon_lists",
]

OPERATION_NAME = "wiki_generation"


def page_question(page: WikiPage, siblings: list[str] | None = None) -> str:
    parts = [
        f'Write the "{page.title}" page of this repository\'s wiki.',
        f"It should explain: {page.purpose}.",
        "",
        "STRUCTURE",
        "A reader should be able to stop after the first two sections and "
        "already know what this subsystem is and where it lives. Order the "
        "page so that is true.",
        "",
        "1. SUMMARY. One to three sentences, no heading, no citation. What "
        "this is and why it matters. Not a list of what the page will cover.",
        "2. `## At a glance`. A table of the moving parts, one row each: "
        "| Component | Location | Responsibility |. This is where file paths "
        "belong, so the prose does not have to carry them. Include it only "
        "with three or more real rows.",
        "3. THE SUBSTANCE, in `##` sections named after behaviour, never "
        "after a file or class. Explain how it works, what the key functions "
        "and classes are for, and why it is built this way.",
        "4. `## Runtime flow`, when execution order is not obvious: a "
        "numbered list of the steps a request, job or startup actually takes. "
        "The reader should not have to reconstruct the order from paragraphs.",
        "5. `## Configuration`, when configuration changes runtime behaviour: "
        "a | Variable | Used by | Purpose | table. Never print secrets.",
        "6. `## Implementation notes`, for the small findings worth knowing "
        "but not worth a section: import-time side effects, legacy values, "
        "hardcoded paths, surprising failure behaviour, concurrency "
        "constraints. Write each as a blockquote callout:",
        "",
        "> **Note**: importing the consumer module starts polling. There is "
        "no explicit start() call.",
        "",
        "Every section above is OPTIONAL except the summary and the "
        "substance. Drop a section rather than pad it. An 'At a glance' "
        "table with two rows, or a 'Configuration' section listing one "
        "variable nothing reads, makes the page worse.",
        "",
        "SOURCES ONCE PER SECTION, NOT PER SENTENCE",
        "Close each `##` section with a single line in EXACTLY this form, "
        "with the bold marker and each reference in backticks:",
        "",
        "**Sources:** `path/to/file.ts:12-48`, `path/to/other.ts:90-104`",
        "",
        "That exact shape matters twice over. The reader's UI turns a "
        "backticked `path:start-end` into a clickable source link, and the "
        "automated style check treats a line beginning `**Sources:**` as "
        "exempt from the prose rules, so paths there cost you nothing.",
        "",
        "covering everything that section drew on. Write it exactly in that "
        "`path:start-end` form: the reader's UI turns that spelling, and only "
        "that spelling, into a clickable source link, and the same ranges must "
        "appear in the citations you submit.",
        "",
        "Do NOT attach a citation to individual sentences or clauses. That "
        "requirement is what turns pages into transcripts: if every clause has "
        "to point at a line range, you end up writing one clause per statement "
        "in the file, in file order. The section-level line frees a paragraph "
        "to make ONE point that spans many lines of code, or none at all.",
        "",
        "ONE IDEA PER PARAGRAPH",
        "Keep paragraphs to two or three sentences, each making a single "
        "point, then start a new one. A paragraph that sweeps through several "
        "files or several methods is doing the work of a list or a table.",
        "",
        "Across the whole PAGE, draw on at least four different files and cite "
        "all of them. This is a floor for the page, never a quota for a "
        "paragraph: breadth of research must not become density of prose.",
        "",
        "DIAGRAMS",
        "Include at least one mermaid diagram, and more wherever they earn "
        "their place: architecture, data flow, a request or job lifecycle, a "
        "state machine, a class or type hierarchy. Put each in a ```mermaid "
        "fenced block, with a sentence before it saying what it shows.",
        "",
        "Rules that keep them readable:",
        "- Use `graph TD` (top down) for flow diagrams. Never `graph LR`: a "
        "wide diagram does not fit a documentation column.",
        "- Keep node labels to 3-4 words.",
        "- Put the real file or symbol name in a node where it helps, so the "
        "diagram doubles as an index into the code.",
        "- For sequence diagrams start with `sequenceDiagram`, declare every "
        "participant up front, and label arrows with a colon: `A->>B: Label`.",
        "- Draw only what the code shows. A diagram is a claim like any other.",
    ]
    if page.relevant_files:
        parts.append("")
        parts.append("START HERE")
        parts.append(
            "These files were chosen for this page when the wiki was planned: "
            + ", ".join(page.relevant_files)
            + ". Read them before searching. Any README or docs among them "
            "explain this topic in the maintainers' own words, which is better "
            "material than the code alone. Search for more once you know what "
            "is missing."
        )
    if siblings:
        others = ", ".join(f'"{t}"' for t in siblings if t != page.title)
        if others:
            parts.append("")
            parts.append("LINKING TO OTHER PAGES")
            if page.related_pages:
                chosen = ", ".join(
                    f'"{t}"' for t in page.related_pages if t != page.title
                )
                parts.append(
                    f"Link to these, chosen for this page when the wiki was "
                    f"planned: {chosen}. Every one of them should appear in the "
                    f"'Related pages:' line. Other pages exist ({others}) and "
                    f"you may link them inline where you genuinely defer to "
                    f"them, but do not list them all."
                )
            else:
                parts.append(f"Other pages in this wiki: {others}.")
            parts.append(
                "Link to them instead of re-explaining their topic. Write the "
                "link as [Page Title](<Page Title>), with the title inside "
                "angle brackets. The angle brackets are required: a markdown "
                "link target cannot contain spaces without them, so "
                "[Data Layer](Data Layer) renders as dead literal text while "
                "[Data Layer](<Data Layer>) works. Do not invent a path, slug "
                "or .md extension. Link inline wherever you defer to another "
                "page, and end the page with a `## Related pages` section "
                "listing the neighbours a reader would want next. Naming the "
                "boundary is what keeps the wiki from repeating itself: say "
                "in one clause what the other page covers, then stop."
            )
    if page.seed_queries:
        parts.append(f"Start by investigating: {', '.join(page.seed_queries)}.")
    return "\n".join(parts)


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
    answer = runner.ask(page_question(page, siblings))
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
