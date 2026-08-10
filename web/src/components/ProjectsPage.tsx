import { useEffect, useState } from "react"
import {
  ArrowRight,
  BookOpen,
  ExternalLink,
  FileX2,
  FolderGit2,
  GitCommitHorizontal,
  Loader2,
  Plus,
  RefreshCw,
  TriangleAlert,
} from "lucide-react"
import { ApiError, api, type RepoEntry } from "@/lib/api"
import { cn } from "@/lib/utils"
import { navigate } from "@/lib/router"
import { lastIndexedLabel, repoName } from "@/lib/repo"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { IgnoreEditor } from "@/components/IgnoreEditor"

type Load =
  | { kind: "loading" }
  | { kind: "ready"; current: string | null; repos: RepoEntry[] }
  | { kind: "error"; message: string }

export function ProjectsPage() {
  const [load, setLoad] = useState<Load>({ kind: "loading" })
  const [opening, setOpening] = useState<string | null>(null)
  const [newPath, setNewPath] = useState("")
  const [newIgnore, setNewIgnore] = useState("")
  const [showNewIgnore, setShowNewIgnore] = useState(false)
  const [indexing, setIndexing] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)
  const [refreshing, setRefreshing] = useState<string | null>(null)
  const [editingIgnore, setEditingIgnore] = useState<string | null>(null)
  const [lastRefresh, setLastRefresh] = useState<{ repo: string; message: string } | null>(null)

  async function refresh() {
    setLoad({ kind: "loading" })
    try {
      const list = await api.repos()
      setLoad({ kind: "ready", current: list.current, repos: list.repos })
    } catch (e) {
      setLoad({
        kind: "error",
        message: e instanceof Error ? e.message : "Could not load your projects",
      })
    }
  }

  useEffect(() => {
    void refresh()
    const pending = sessionStorage.getItem("cartograph:pending-repo")
    if (pending) {
      setNewPath(pending)
      sessionStorage.removeItem("cartograph:pending-repo")
    }
  }, [])

  async function open(path: string) {
    if (opening) return
    setOpening(path)
    setActionError(null)
    try {
      const current = load.kind === "ready" ? load.current : null
      if (path !== current) await api.switchRepo(path)
      navigate("wiki")
    } catch (e) {
      setActionError(e instanceof ApiError ? e.message : "Could not open that project")
    } finally {
      setOpening(null)
    }
  }

  async function reindex(path: string) {
    if (refreshing) return
    setRefreshing(path)
    setActionError(null)
    setLastRefresh(null)
    try {
      const summary = await api.index(path)
      const changed = summary.changed_files.length + summary.deleted_files.length
      setLastRefresh({
        repo: path,
        message: summary.full_reindex
          ? `Rebuilt from scratch — ${summary.reason || "no usable history"}.`
          : changed === 0
            ? "Already up to date — nothing new committed."
            : `${changed} file${changed === 1 ? "" : "s"} changed. Affected wiki pages will regenerate on open.`,
      })
      await refresh()
    } catch (e) {
      setActionError(e instanceof ApiError ? e.message : "Re-index failed")
    } finally {
      setRefreshing(null)
    }
  }

  async function indexNew(e: React.FormEvent) {
    e.preventDefault()
    if (!newPath.trim() || indexing) return
    setIndexing(true)
    setActionError(null)
    try {
      await api.index(newPath.trim(), true, newIgnore.trim() || undefined)
      setNewPath("")
      setNewIgnore("")
      navigate("wiki")
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : "Indexing failed")
    } finally {
      setIndexing(false)
    }
  }

  const repos = load.kind === "ready" ? load.repos : []
  const current = load.kind === "ready" ? load.current : null

  return (
    <main className="mx-auto w-full max-w-6xl px-5 py-12 sm:px-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-muted-foreground">
            Indexed on this machine
          </p>
          <h1 className="mt-3 text-3xl font-medium tracking-[-0.03em] sm:text-4xl">My projects</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Open a repository you have already mapped, or index a new one below.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={refresh} disabled={load.kind === "loading"}>
          <RefreshCw className={cn("h-3.5 w-3.5", load.kind === "loading" && "animate-spin")} />
          Refresh
        </Button>
      </div>

      {actionError && (
        <div className="mt-6 flex items-start gap-2 rounded-lg border border-rust/40 bg-rust/5 p-3 text-sm text-rust">
          <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{actionError}</span>
        </div>
      )}

      {load.kind === "error" && (
        <div className="mt-6 rounded-lg border border-rust/40 bg-rust/5 p-4">
          <p className="text-sm font-medium text-rust">Couldn't load your projects</p>
          <p className="mt-1 text-sm text-muted-foreground">{load.message}</p>
          <Button size="sm" variant="outline" className="mt-3" onClick={refresh}>
            <RefreshCw className="h-3.5 w-3.5" />
            Try again
          </Button>
        </div>
      )}

      {load.kind === "loading" && (
        <div className="mt-10 flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" />
          Reading the index…
        </div>
      )}

      {load.kind === "ready" && repos.length === 0 && (
        <div className="mt-10 rounded-xl border border-dashed p-10 text-center">
          <FolderGit2 className="mx-auto h-6 w-6 text-muted-foreground" />
          <p className="mt-4 text-[15px] font-medium">No repositories mapped yet</p>
          <p className="mx-auto mt-1.5 max-w-sm text-sm text-muted-foreground">
            Index your first repository below. cartograph reads it from disk and builds the wiki
            locally.
          </p>
        </div>
      )}

      {repos.length > 0 && (
        <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {repos.map((repo) => {
            const active = repo.path === current
            const name = repoName(repo.path, repo.commit)
            const indexed = lastIndexedLabel(repo.indexed_at, repo.commit)
            return (
              <div
                key={repo.path}
                className={cn(
                  "group flex flex-col rounded-xl border bg-card p-5 transition-colors",
                  active ? "border-cyan/50" : "hover:border-cyan/40",
                )}
              >
                <div className="flex items-center gap-2">
                  <FolderGit2 className="h-4 w-4 shrink-0 text-cyan" />
                  <span className="truncate text-[15px] font-medium">{name}</span>
                  {active && (
                    <span className="ml-auto shrink-0 rounded-full border border-cyan/40 px-2 py-0.5 font-mono text-[10px] uppercase tracking-[0.12em] text-cyan">
                      Open
                    </span>
                  )}
                </div>

                <p className="mt-2 truncate font-mono text-[11px] text-muted-foreground">
                  {repo.commit?.remote_url ?? repo.path}
                </p>

                {repo.commit ? (
                  <div className="mt-4 rounded-lg border bg-secondary/30 p-3">
                    <div className="flex items-center gap-1.5 font-mono text-[11px] text-muted-foreground">
                      <GitCommitHorizontal className="h-3.5 w-3.5 text-cyan" />
                      <span className="text-foreground">{repo.commit.short_sha}</span>
                      {repo.commit.branch && <span>on {repo.commit.branch}</span>}
                      {repo.commit.commit_url && (
                        <a
                          href={repo.commit.commit_url}
                          target="_blank"
                          rel="noreferrer"
                          className="ml-auto text-muted-foreground transition-colors hover:text-cyan"
                          aria-label="View commit on the host"
                        >
                          <ExternalLink className="h-3 w-3" />
                        </a>
                      )}
                    </div>
                    <p className="mt-1.5 line-clamp-2 text-[13px] leading-snug text-foreground/85">
                      {repo.commit.message}
                    </p>
                    <p className="mt-1 text-[11px] text-muted-foreground">
                      {repo.commit.author} · {new Date(repo.commit.committed_at).toLocaleDateString()}
                    </p>
                  </div>
                ) : (
                  <p className="mt-4 rounded-lg border border-dashed p-3 text-[13px] text-muted-foreground">
                    Not a git repository — indexed from disk.
                  </p>
                )}

                <div className="mt-4 flex items-center justify-between gap-3 font-mono text-[11px] text-muted-foreground">
                  <span>{repo.chunk_count.toLocaleString()} chunks</span>
                  {indexed && <span className="truncate">{indexed}</span>}
                </div>

                <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2">
                  <button
                    type="button"
                    onClick={() => open(repo.path)}
                    disabled={opening !== null}
                    className="inline-flex items-center gap-1.5 rounded-md text-sm text-muted-foreground transition-colors hover:text-cyan focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-60"
                  >
                    {opening === repo.path ? (
                      <>
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        Opening…
                      </>
                    ) : (
                      <>
                        <BookOpen className="h-3.5 w-3.5" />
                        Open wiki
                        <ArrowRight className="h-3.5 w-3.5" />
                      </>
                    )}
                  </button>

                  <button
                    type="button"
                    onClick={() => reindex(repo.path)}
                    disabled={refreshing !== null}
                    title="Pull new commits and re-index what changed"
                    className="inline-flex items-center gap-1.5 rounded-md text-sm text-muted-foreground transition-colors hover:text-cyan focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-60"
                  >
                    <RefreshCw
                      className={cn("h-3.5 w-3.5", refreshing === repo.path && "animate-spin")}
                    />
                    {refreshing === repo.path ? "Re-indexing…" : "Re-index"}
                  </button>

                  <button
                    type="button"
                    onClick={() =>
                      setEditingIgnore((v) => (v === repo.path ? null : repo.path))
                    }
                    className="inline-flex items-center gap-1.5 rounded-md text-sm text-muted-foreground transition-colors hover:text-cyan focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    <FileX2 className="h-3.5 w-3.5" />
                    Ignore rules
                  </button>
                </div>

                {lastRefresh?.repo === repo.path && (
                  <p className="mt-3 rounded-md border border-cyan/30 bg-cyan/5 p-2.5 text-[13px] leading-snug text-foreground/80">
                    {lastRefresh.message}
                  </p>
                )}

              </div>
            )
          })}
        </div>
      )}

      {editingIgnore && (
        <IgnoreEditor
          repo={editingIgnore}
          label={repoName(editingIgnore, repos.find((r) => r.path === editingIgnore)?.commit)}
          onClose={() => setEditingIgnore(null)}
        />
      )}

      <form onSubmit={indexNew} className="mt-12 rounded-xl border bg-secondary/25 p-5 sm:p-6">
        <label htmlFor="new-repo" className="flex items-center gap-2 text-[15px] font-medium">
          <Plus className="h-4 w-4 text-cyan" />
          Index a new repository
        </label>
        <p className="mt-1.5 text-sm text-muted-foreground">
          Paste a git URL and cartograph clones it, or give a local directory path the backend can
          read.
        </p>

        <div className="mt-4 flex flex-col gap-2 sm:flex-row">
          <Input
            id="new-repo"
            value={newPath}
            onChange={(e) => setNewPath(e.target.value)}
            placeholder="https://github.com/owner/repo  ·  owner/repo  ·  ./src"
            className="font-mono text-[13px]"
            disabled={indexing}
          />
          <Button type="submit" disabled={indexing || !newPath.trim()}>
            {indexing ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Indexing…
              </>
            ) : (
              "Index repository"
            )}
          </Button>
        </div>

        <button
          type="button"
          onClick={() => setShowNewIgnore((v) => !v)}
          className="mt-3 inline-flex items-center gap-1.5 text-[13px] text-muted-foreground transition-colors hover:text-cyan"
        >
          <FileX2 className="h-3.5 w-3.5" />
          {showNewIgnore ? "Hide ignore rules" : "Add ignore rules first (optional)"}
        </button>

        {showNewIgnore && (
          <div className="mt-2">
            <p className="mb-2 text-[13px] text-muted-foreground">
              Skip vendored or generated trees before the first pass, so you don't pay to embed
              them. Written to <span className="font-mono text-[12px]">.cartographignore</span> in
              the repo — for a git URL, in the clone.
            </p>
            <textarea
              value={newIgnore}
              onChange={(e) => setNewIgnore(e.target.value)}
              placeholder={"*.test.ts\n**/__snapshots__/*\ndocs/generated"}
              spellCheck={false}
              rows={5}
              disabled={indexing}
              className="w-full resize-y rounded-md border bg-background p-3 font-mono text-[12px] leading-relaxed outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
          </div>
        )}

        {indexing && (
          <p className="mt-2 font-mono text-[11px] text-muted-foreground">
            Cloning if needed, then embedding every chunk — a large repo takes a while.
          </p>
        )}
      </form>
    </main>
  )
}
