import { useEffect, useState } from "react"
import { Check, ChevronsUpDown, FolderGit2, Loader2, Plus, TriangleAlert } from "lucide-react"
import { ApiError, api, type RepoEntry } from "@/lib/api"
import { cn } from "@/lib/utils"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog"

// One modal for both "switch to an already-indexed repo" and "index a new
// one". Switching goes through POST /repos/switch (instant, no re-embedding).
export function RepoSwitcher({
  currentRepo,
  onSwitched,
  onIndexed,
}: {
  currentRepo: string | null
  onSwitched: (repo: string) => void
  onIndexed: (repo: string) => void
}) {
  const [open, setOpen] = useState(false)
  const [repos, setRepos] = useState<RepoEntry[] | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [switching, setSwitching] = useState<string | null>(null)
  const [newPath, setNewPath] = useState("")
  const [indexing, setIndexing] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    setLoadError(null)
    api
      .repos()
      .then((r) => setRepos(r.repos))
      .catch((e) => setLoadError(e instanceof Error ? e.message : "Could not load repos"))
  }, [open])

  async function handleSwitch(path: string) {
    if (path === currentRepo || switching) return
    setSwitching(path)
    setActionError(null)
    try {
      const result = await api.switchRepo(path)
      onSwitched(result.repo)
      setOpen(false)
    } catch (e) {
      setActionError(e instanceof ApiError ? e.message : "Switch failed")
    } finally {
      setSwitching(null)
    }
  }

  async function handleIndexNew(e: React.FormEvent) {
    e.preventDefault()
    if (!newPath.trim() || indexing) return
    setIndexing(true)
    setActionError(null)
    try {
      const summary = await api.index(newPath.trim())
      onIndexed(summary.repo)
      setNewPath("")
      setOpen(false)
    } catch (e) {
      setActionError(e instanceof ApiError ? e.message : "Indexing failed")
    } finally {
      setIndexing(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <Button
        variant="outline"
        size="sm"
        onClick={() => setOpen(true)}
        className="ml-1 hidden min-w-0 max-w-[280px] justify-between gap-2 font-mono text-xs md:flex"
      >
        <span className="truncate">{currentRepo ?? "No repo selected"}</span>
        <ChevronsUpDown className="h-3 w-3 shrink-0 opacity-50" />
      </Button>

      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle>Switch repository</DialogTitle>
          <DialogDescription>
            Pick a repo you've already indexed, or index a new one.
          </DialogDescription>
        </DialogHeader>

        <div className="max-h-64 space-y-1 overflow-y-auto">
          {loadError && (
            <div className="rounded-md border border-rust/40 bg-rust/5 p-2.5 text-xs text-rust">
              {loadError}
            </div>
          )}
          {repos === null && !loadError && (
            <div className="flex items-center gap-2 py-3 text-sm text-muted-foreground">
              <Loader2 className="h-3.5 w-3.5 animate-spin" /> Loading…
            </div>
          )}
          {repos?.length === 0 && (
            <p className="py-2 text-sm text-muted-foreground">No repos indexed yet.</p>
          )}
          {repos?.map((r) => {
            const active = r.path === currentRepo
            return (
              <button
                key={r.path}
                type="button"
                onClick={() => handleSwitch(r.path)}
                disabled={switching !== null}
                className={cn(
                  "flex w-full items-center gap-2.5 rounded-md border px-3 py-2 text-left transition-colors disabled:opacity-60",
                  active ? "border-primary/40 bg-accent" : "hover:bg-secondary/60",
                )}
              >
                <FolderGit2 className="h-4 w-4 shrink-0 text-muted-foreground" />
                <div className="min-w-0 flex-1">
                  <div className="truncate font-mono text-xs">{r.path}</div>
                  <div className="text-[11px] text-muted-foreground">
                    {r.chunk_count.toLocaleString()} chunks
                    {r.indexed_at ? ` · indexed ${new Date(r.indexed_at).toLocaleDateString()}` : ""}
                  </div>
                </div>
                {switching === r.path ? (
                  <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin" />
                ) : active ? (
                  <Check className="h-3.5 w-3.5 shrink-0 text-primary" />
                ) : null}
              </button>
            )
          })}
        </div>

        <form onSubmit={handleIndexNew} className="space-y-2 border-t pt-3">
          <label htmlFor="new-repo-path" className="flex items-center gap-1.5 text-xs font-medium">
            <Plus className="h-3.5 w-3.5" /> Index a new repository
          </label>
          <div className="flex gap-2">
            <Input
              id="new-repo-path"
              value={newPath}
              onChange={(e) => setNewPath(e.target.value)}
              placeholder="github.com/owner/repo or ./src"
              className="font-mono text-[13px]"
              disabled={indexing}
            />
            <Button type="submit" size="sm" disabled={indexing || !newPath.trim()}>
              {indexing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : "Index"}
            </Button>
          </div>
          {indexing && (
            <p className="text-[11px] text-muted-foreground">
              First index embeds every chunk — this can take a while.
            </p>
          )}
        </form>

        {actionError && (
          <div className="flex items-start gap-2 rounded-md border border-rust/40 bg-rust/5 p-2.5 text-xs text-rust">
            <TriangleAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span>{actionError}</span>
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}
