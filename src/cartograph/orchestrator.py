from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from threading import RLock

from src.cartograph.agent.budget import DbResumeStore, ResumeState, UsageLimitReached
from src.cartograph.agent.runner import AgentRunner, plain_invoke
from src.cartograph.agent.tools import CodeTools, ToolContext
from src.cartograph.db import Database, RepoRecord
from src.cartograph.index.graph import CodeGraph, build_graph, extract_imported_names
from src.cartograph.index.incremental import (
    IndexState,
    apply_changeset,
    compute_changeset,
    current_head_sha,
)
from src.cartograph.index.repo_map import RepoMap, build_repo_map
from src.cartograph.index.store import CodeVectorStore, VoyageCodeEmbedder
from src.cartograph.ingest.chunker import chunk_repo
from src.cartograph.ingest.loader import load_repo
from src.cartograph.models import Answer, Chunk
from src.cartograph.orchestrator_helpers import page_is_current
from src.cartograph.wiki.diagrams import module_dependency_diagram
from src.cartograph.wiki.pages import OPERATION_NAME, generate_all
from src.cartograph.wiki.planner import WikiPage, WikiPlan, plan_wiki


@dataclass
class IndexArtifacts:
    repo: str
    chunks: list[Chunk]
    store: CodeVectorStore
    repo_map: RepoMap
    graph: CodeGraph
    chunks_by_id: dict[str, Chunk] = field(default_factory=dict)


class Orchestrator:
    def __init__(self, db: Database | None = None, rehydrate: bool = True):
        self.artifacts: IndexArtifacts | None = None
        self.runner: AgentRunner | None = None
        # Cached wiki, so GET /wiki doesn't regenerate on every request.
        self.wiki: dict | None = None
        # Cached page outline, reused across a paused/resumed wiki build.
        self._plan = None
        self.db = db or Database()
        self.repo_record: RepoRecord | None = None
        # Sync endpoints run in a threadpool, so /repos/switch can swap
        # state mid-build. This lock guards the swap; long operations
        # snapshot what they need and never re-read self afterwards.
        self._lock = RLock()
        if rehydrate:
            self._rehydrate()

    def _invalidate_wiki(self, changed_files: set[str] | None = None) -> None:
        # With changed_files, only pages citing those files are dropped; the
        # rest become a resume checkpoint so the next build merges instead
        # of regenerating the whole wiki.
        if self.repo_record is None:
            self.wiki = None
            self._plan = None
            return

        if changed_files is None:
            self.wiki = None
            self._plan = None
            self.db.clear_wiki(self.repo_record.id)
            self.db.clear_resume(self.repo_record.id, OPERATION_NAME)
            return

        repo_path = self.artifacts.repo if self.artifacts else self.repo_record.path
        existing = self.wiki or self.db.load_wiki(self.repo_record.id, repo_path)
        survivors = (
            [p for p in existing["pages"] if page_is_current(p, changed_files)]
            if existing else []
        )

        if not survivors:
            self.wiki = None
            self._plan = None
            self.db.clear_wiki(self.repo_record.id)
            self.db.clear_resume(self.repo_record.id, OPERATION_NAME)
            return

        DbResumeStore(self.db, self.repo_record.id, OPERATION_NAME).save(
            ResumeState(
                operation=OPERATION_NAME,
                total_steps=len(existing["pages"]),
                completed_steps=[p["title"] for p in survivors],
                step_outputs={p["title"]: p for p in survivors},
            )
        )
        self.db.clear_wiki(self.repo_record.id, keep_plan=True)
        self.wiki = None

    def _activate(self, record: RepoRecord) -> None:
        # Shared by startup rehydration and switch_repo(); wiki is read back
        # from SQLite rather than rebuilt.
        files, _ = load_repo(record.path)
        chunks = chunk_repo(files)
        repo_map = build_repo_map(files)
        graph = build_graph(chunks, repo_map.symbols)
        store = CodeVectorStore(VoyageCodeEmbedder(), collection=record.collection)
        # Swap the whole set atomically, or a reader could see one repo's
        # artifacts paired with another's runner/record.
        with self._lock:
            self.artifacts = IndexArtifacts(record.path, chunks, store, repo_map, graph,
                                            {c.id: c for c in chunks})
            self.repo_record = record
            self._build_runner()
            self.wiki = self.db.load_wiki(record.id, record.path)
        # Reload THIS repo's own plan rather than carrying over whichever
        # plan was cached before switch_repo() ran.
        plan_pages = self.db.load_plan(record.id)
        with self._lock:
            self._plan = (
                WikiPlan(pages=[WikiPage(**p) for p in plan_pages]) if plan_pages else None
            )

    def _rehydrate(self) -> None:
        # Tries every repo, most-recent first, so one stale/deleted entry
        # can't permanently block rehydration of a real, usable repo.
        for record in self.db.list_repos():
            if not Path(record.path).is_dir():
                continue
            try:
                self._activate(record)
                return
            except Exception:
                # A corrupt store for THIS repo must not stop the server
                # from booting or from trying the next candidate.
                continue
        self.artifacts = None
        self.runner = None
        self.repo_record = None

    def switch_repo(self, path: str) -> dict:
        # A repo that's never been indexed is a 400; POST /index handles that.
        record = self.db.get_repo(path)
        if record is None:
            raise ValueError(f"{path!r} has never been indexed — index it first.")
        if not Path(record.path).is_dir():
            raise ValueError(f"{record.path!r} no longer exists on disk.")
        self._activate(record)
        return {
            "repo": record.path,
            "chunk_count": len(self.artifacts.chunks),
            "languages": sorted({c.language for c in self.artifacts.chunks if c.language}),
            "sha": record.head_sha,
        }

    # ---- INDEX FLOW ----
    def index(self, repo: str, incremental: bool = True) -> dict:
        # Incremental re-index reuses the existing store and only re-embeds
        # changed files; otherwise this falls through to a full ingest.
        record = self.db.get_repo(repo)
        changeset = None
        if incremental and record is not None:
            # Per-repo state, so indexing repo B can't diff against repo A's history.
            last_sha, chunk_hashes = self.db.load_index_state(record.id)
            state = IndexState(repo=repo, last_sha=last_sha, chunk_hashes=chunk_hashes)
            changeset = compute_changeset(repo, state)
            # Both required: no artifacts in memory yet, or a different repo
            # is currently active (its store belongs to a different collection).
            same_repo_active = (
                self.artifacts is not None
                and self.repo_record is not None
                and self.repo_record.id == record.id
            )
            if not changeset.full_reindex and same_repo_active:
                # Only the embedding calls are skipped for unchanged files;
                # repo_map/graph are cheap to rebuild fresh from local parsing.
                apply_changeset(changeset, repo, self.artifacts.store, state)
                files, _ = load_repo(repo)
                chunks = chunk_repo(files)
                repo_map = build_repo_map(files)
                graph = build_graph(chunks, repo_map.symbols)
                self.artifacts = IndexArtifacts(
                    repo, chunks, self.artifacts.store, repo_map, graph,
                    {c.id: c for c in chunks},
                )
                self._build_runner()
                self._invalidate_wiki(
                    set(changeset.changed_files) | set(changeset.deleted_files)
                )
                self.db.save_index_state(record.id, current_head_sha(repo),
                                         {c.id: c.content_hash for c in chunks})
                return {
                    "repo": repo,
                    "incremental": True,
                    "changed_files": changeset.changed_files,
                    "deleted_files": changeset.deleted_files,
                    "full_reindex": False,
                    "reason": changeset.reason,
                    "chunk_count": len(chunks),
                }

        # ---- full index ----
        record = self.db.upsert_repo(repo, current_head_sha(repo))
        files, _ = load_repo(repo)
        chunks = chunk_repo(files)
        store = CodeVectorStore(VoyageCodeEmbedder(), collection=record.collection)
        # Drop this repo's previous chunks, or deleted code keeps surfacing
        # in semantic search forever.
        _, previous_hashes = self.db.load_index_state(record.id)
        if previous_hashes:
            store.delete(list(previous_hashes))
        store.add(chunks)
        repo_map = build_repo_map(files)
        graph = build_graph(chunks, repo_map.symbols)
        self.artifacts = IndexArtifacts(repo, chunks, store, repo_map, graph,
                                        {c.id: c for c in chunks})
        self.repo_record = record
        self._build_runner()
        self._invalidate_wiki()
        self.db.save_index_state(record.id, current_head_sha(repo),
                                 {c.id: c.content_hash for c in chunks})
        return {
            "repo": repo,
            "incremental": False,
            "changed_files":  [],
            "deleted_files": [],
            "full_reindex": True,
            "reason": changeset.reason if changeset else "initial index",
            "chunk_count": len(chunks),
            "languages": list({c.language for c in chunks}),
            "sha": current_head_sha(repo),
        }

    def _build_runner(self) -> None:
        if not self.artifacts:
            raise ValueError("No index artifacts available; call index() first.")
        # Deliberately not invalidating the wiki here: this also runs during
        # rehydrate, where the index hasn't actually changed. index() is
        # where real code changes get invalidated instead.
        ctx = ToolContext(
            store=self.artifacts.store,
            repo_map=self.artifacts.repo_map,
            graph=self.artifacts.graph,
            chunks_by_id=self.artifacts.chunks_by_id,
        )
        tools = CodeTools(ctx)
        valid_files = {c.file_path for c in self.artifacts.chunks}
        file_line_counts = {}
        for c in self.artifacts.chunks:
            file_line_counts[c.file_path] = max(file_line_counts.get(c.file_path, 0), c.end_line)
        # Accept both the bare name and "Class.method", since the model may write either.
        known_symbols = {s.name for s in self.artifacts.repo_map.symbols}
        known_symbols |= {
            f"{s.parent}.{s.name}"
            for s in self.artifacts.repo_map.symbols
            if s.parent
        }
        # Library/stdlib imports count as known too, or correct pages get
        # marked unverified for naming a third-party symbol.
        for chunk in self.artifacts.chunks:
            known_symbols.update(extract_imported_names(chunk))
        self.runner = AgentRunner(
            tools, valid_files, file_line_counts, known_symbols,
            repo_path=self.artifacts.repo,
        )

    # ---- QUERY FLOW ----
    def ask(self, question: str, on_event=None) -> Answer:
        # on_event receives each AgentStep as it happens, so the SSE
        # endpoint can stream it live instead of replaying it at the end.
        if self.runner is None:
            return Answer(
                text="No repo has been indexed yet — call index(repo) first.",
                grounded=False,
            )
        return self.runner.ask(question, on_event)

    # ---- WIKI FLOW ----
    def build_wiki(self, resume: bool = True, max_pages: int | None = None) -> dict:
        # generate_all() checkpoints after every page, so calling this again
        # after a pause resumes. Snapshot everything up front: this runs for
        # minutes and a concurrent /repos/switch must not save under the wrong repo_id.
        with self._lock:
            if self.artifacts is None or self.runner is None:
                raise ValueError("No repo has been indexed yet — call index(repo) first.")
            artifacts = self.artifacts
            runner = self.runner
            record = self.repo_record

            # Fall back to whatever is already persisted for this repo.
            if self.wiki is None and record is not None:
                self.wiki = self.db.load_wiki(record.id, artifacts.repo)
            cached = self.wiki
            plan = self._plan

        # `pages` is part of the condition: a build where every page failed
        # would otherwise serve an empty wiki forever.
        if cached is not None and not cached.get("paused") and cached.get("pages"):
            return cached  # already built; regenerating costs many agent calls

        # Below this point UsageLimitReached can be raised, and we still owe
        # the caller whatever pages already completed.
        partial = cached
        try:
            # Reuse the outline across a paused/resumed run — re-planning
            # could rename a page and orphan its already-finished work.
            if plan is None:
                plan = plan_wiki(artifacts.repo_map, self._read_readme(artifacts), plain_invoke)
                # Persist immediately, before generation risks a usage-limit exception.
                if record is not None:
                    self.db.save_plan(
                        record.id,
                        [
                            {"title": p.title, "purpose": p.purpose,
                             "parent": p.parent, "seed_queries": p.seed_queries,
                             "relevant_files": p.relevant_files,
                             "related_pages": p.related_pages}
                            for p in plan.pages
                        ],
                    )
                self._adopt_plan(record, plan)
            # Per-repo checkpoint, so two repos can't restore each other's pages.
            checkpoint = DbResumeStore(self.db, record.id, OPERATION_NAME) if record else None
            result = generate_all(plan.pages, runner, resume=resume,
                                  max_pages=max_pages, checkpoint=checkpoint)
        except UsageLimitReached as e:
            # plan_wiki() is itself a model call, so the limit can land
            # before generate_all's own pause handling gets a chance to run.
            if partial is None:
                raise
            partial["paused"] = True
            if e.reset_at is not None:
                partial["resume_after"] = e.reset_at.isoformat()
            if record is not None:
                self.db.save_wiki(record.id, partial)
            self._adopt_wiki(record, partial)
            return partial

        wiki: dict = {
            "repo": artifacts.repo,
            "pages": [
                {
                    "title": p.title,
                    "parent": p.parent,
                    "markdown": p.markdown,
                    "grounded": p.grounded,
                    "citations": [c.model_dump() for c in p.citations],
                }
                for p in result.pages
            ],
            "diagram": module_dependency_diagram(artifacts.repo_map, artifacts.graph),
            "paused": result.paused,
            "resume_after": result.resume_after,
            "failed_titles": result.failed_titles,
            "planned_count": len(plan.pages),
        }
        # Persist even when paused — those pages already cost real usage.
        if record is not None:
            self.db.save_wiki(record.id, wiki)
        self._adopt_wiki(record, wiki)
        return wiki

    def retry_failed_pages(self) -> dict:
        # Clears only the cached wiki SUMMARY (wiki_meta/wiki_pages), not the
        # resume checkpoint, so the next build_wiki() skips every page that's
        # still in the checkpoint's completed_steps (everything that
        # succeeded) and regenerates only what's missing — the failed
        # titles. A no-op if nothing failed.
        with self._lock:
            if self.artifacts is None or self.runner is None:
                raise ValueError("No repo has been indexed yet — call index(repo) first.")
            record = self.repo_record
            if record is None or self.wiki is None or not self.wiki.get("failed_titles"):
                return self.wiki or {}
            self.db.clear_wiki(record.id, keep_plan=True)
            self.wiki = None
        return self.build_wiki(resume=True)

    def _adopt_wiki(self, record: RepoRecord | None, wiki: dict) -> None:
        # Cache a finished build only if its repo is still the active one.
        with self._lock:
            if record is not None and self.repo_record is not None \
                    and record.id == self.repo_record.id:
                self.wiki = wiki

    def _adopt_plan(self, record: RepoRecord | None, plan) -> None:
        with self._lock:
            if record is not None and self.repo_record is not None \
                    and record.id == self.repo_record.id:
                self._plan = plan

    def _read_readme(self, artifacts: IndexArtifacts | None = None) -> str | None:
        artifacts = artifacts or self.artifacts
        if artifacts is None:
            return None
        root = Path(artifacts.repo)
        for name in ("README.md", "README.rst", "README.txt", "README"):
            candidate = root / name
            if candidate.is_file():
                try:
                    return candidate.read_text(encoding="utf-8")[:8000]
                except (UnicodeDecodeError, OSError):
                    return None
        return None
