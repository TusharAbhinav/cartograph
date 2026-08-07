# src/cartograph/wiki/planner.py
# Before writing any pages, the LLM designs the page hierarchy from the
# file tree + README + repo map. The wiki is only as good as its outline.

from __future__ import annotations

from dataclasses import dataclass, field

from src.cartograph.index.repo_map import RepoMap


@dataclass
class WikiPage:
    title: str
    purpose: str
    parent: str | None = None
    seed_queries: list[str] = field(default_factory=list)
    # Without a nominated file/link list, a page guessed its cross-links
    # from a cold search and linking was scattershot.
    relevant_files: list[str] = field(default_factory=list)
    related_pages: list[str] = field(default_factory=list)


@dataclass
class WikiPlan:
    pages: list[WikiPage] = field(default_factory=list)

    def tree(self) -> str:
        return "\n".join(
            f"{page.title} (parent={page.parent or 'None'})" for page in self.pages
        )


def page_budget(file_count: int) -> tuple[int, int]:
    # A floor as well as a ceiling — a tighter band once produced 8 thin
    # pages for a 129-file repo instead of the fuller wiki this range gives.
    if file_count <= 15:
        return 6, 10
    if file_count <= 40:
        return 10, 16
    if file_count <= 80:
        return 14, 22
    if file_count <= 150:
        return 20, 30
    if file_count <= 400:
        return 28, 40
    return 35, 50


def build_planning_prompt(repo_map: RepoMap, readme: str | None) -> str:
    file_count = len(repo_map.by_file)
    low, high = page_budget(file_count)

    return f"""
You are a wiki planner. Design the page outline for a documentation wiki
about ONE repository.

THE REPOSITORY ({file_count} indexed files)
{repo_map.render_skeleton()}

README:
{readme or "(no README)"}

THE CODE IS THE ONLY SOURCE OF TRUTH.
The file list above is everything that was indexed. A README can be stale,
aspirational, or copied from a different project — it routinely describes
frameworks and directories that no longer exist. Never plan a page from a
README claim you cannot see backed by real files above. If the README
describes a subsystem with no corresponding files, it is not in this repo.

PLAN BY BEHAVIOUR, NOT BY FILE
The most common failure is emitting one page per source file, which produces
thin, repetitive pages that each restate their neighbour. Do not do this.

- BAD:  "Catalog Controller", "Category Controller", "Order Controller",
        "Payment Controller"  (four pages mirroring four files)
- GOOD: "Ordering and Fulfilment" — one page covering how an order is placed,
        priced, paid for and tracked, spanning every file involved

Name pages after things the system DOES ("Request Lifecycle", "Authentication
and Permissions", "Payment and Billing"), not after files, directories or
classes. If a title would still make sense with the word "Controller",
"Service" or "Utils" removed, it is probably a file, not a topic.

SHAPE
- Exactly one root page titled "Overview" with parent null.
- Up to three levels. A broad area can be a parent page with its own children,
  for example "Middleware" with a child page per middleware. Prefer a real
  child page over a section inside an already-long page.
- A parent page must be worth reading on its own, introducing its children.
- Produce between {low} and {high} pages. That range is a FLOOR as well as a
  ceiling: fewer than {low} means you have merged topics that deserve their
  own page. A distinct behaviour, middleware, integration, or public API
  surface is worth its own page even when it lives in one file.
- Every page must cover code or documentation that exists. No placeholder or
  "future work" pages.

FAVOUR PAGES THAT CAN BE DRAWN
Every page gets diagrams, so prefer topics with a shape worth drawing:
architecture overviews, data flow, component relationships, request or job
lifecycles, state machines, class and type hierarchies. A page that is only a
list of options is better folded into a table on a neighbouring page.

Return ONLY a JSON array, no prose and no code fences:
[
  {{
    "title": "Overview",
    "purpose": "What the service is, how the code is laid out, and which page covers what.",
    "parent": null,
    "seed_queries": ["entry point", "application setup"],
    "relevant_files": ["README.md", "src/index.ts", "src/app.ts"],
    "related_pages": ["Ordering and Fulfilment"]
  }},
  {{
    "title": "Ordering and Fulfilment",
    "purpose": "How an order is created, priced, paid for and tracked end to end.",
    "parent": "Overview",
    "seed_queries": ["create order", "order status", "fulfilment"],
    "relevant_files": ["src/services/orders.ts", "src/controllers/orders.ts"],
    "related_pages": ["Payment Processing"]
  }}
]

purpose: one sentence on what the page explains, written for an engineer new
to the repo.
seed_queries: 2-4 searches that would retrieve the code this page is about.
relevant_files: 3 or more real paths from the file list above that the writer
should read FIRST. Include README or docs files whenever they explain this
topic, because the maintainers' own words are better source material than the
code alone.
related_pages: the 1-4 other page titles this page should link to. Only titles
that appear in this same plan.
"""


def plan_wiki(repo_map: RepoMap, readme: str | None, llm_invoke) -> WikiPlan:
    # llm_invoke is injected (callable str->str) so this is testable with a
    # fake that returns canned JSON.
    prompt = build_planning_prompt(repo_map, readme)
    raw = llm_invoke(prompt)
    if raw.startswith("```") and raw.endswith("```"):
        raw = "\n".join(raw.splitlines()[1:-1])

    pages = []
    try:
        import json

        page_dicts = json.loads(raw)
        for pd in page_dicts:
            pages.append(
                WikiPage(
                    title=pd["title"],
                    purpose=pd["purpose"],
                    parent=pd.get("parent"),
                    seed_queries=pd.get("seed_queries", []),
                    relevant_files=[str(f) for f in pd.get("relevant_files", []) or []],
                    related_pages=[str(p) for p in pd.get("related_pages", []) or []],
                )
            )
    except (json.JSONDecodeError, KeyError, TypeError) as e:
        print(f"Failed to parse wiki plan JSON: {e}")

    return WikiPlan(pages=pages)
