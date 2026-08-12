from __future__ import annotations

from dataclasses import dataclass, field

from src.cartograph.index.repo_map import RepoMap
from src.cartograph.prompts import planning_prompt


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


def plan_wiki(repo_map: RepoMap, readme: str | None, llm_invoke) -> WikiPlan:
    # llm_invoke is injected (callable str->str) so this is testable with a
    # fake that returns canned JSON.
    prompt = planning_prompt(repo_map, readme)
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
