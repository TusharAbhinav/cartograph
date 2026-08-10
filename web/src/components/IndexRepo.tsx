import { useState } from "react"
import { Loader2, TriangleAlert } from "lucide-react"
import { ApiError, api, type IndexSummary } from "@/lib/api"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Logo } from "@/components/Logo"

// The empty state: point cartograph at a repo. POST /index accepts either
// a local directory path or a git URL, which it clones server-side first.
export function IndexRepo({ onIndexed }: { onIndexed: (s: IndexSummary) => void }) {
  const [repo, setRepo] = useState("./src")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    if (!repo.trim() || busy) return
    setBusy(true)
    setError(null)
    try {
      onIndexed(await api.index(repo.trim()))
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : err instanceof Error
            ? err.message
            : "Indexing failed",
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex min-h-full items-center justify-center p-6">
      <div className="w-full max-w-lg">
        <div className="mb-6">
          <Logo />
        </div>

        <div className="rounded-xl border bg-card p-5 shadow-sm">
          <h2 className="text-base font-semibold">Map a repository</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            cartograph indexes a repo on disk, then generates a grounded wiki you can browse
            and interrogate. Every claim cites real code.
          </p>

          <form onSubmit={submit} className="mt-4 space-y-3">
            <div>
              <label htmlFor="repo" className="mb-1.5 block text-xs font-medium">
                Local repository path
              </label>
              <Input
                id="repo"
                value={repo}
                onChange={(e) => setRepo(e.target.value)}
                placeholder="./src  or  /Users/you/code/project"
                className="font-mono text-[13px]"
                disabled={busy}
                autoFocus
              />
              <p className="mt-1.5 text-[11px] text-muted-foreground">
                A path the backend can read — relative to where the API process is running.
              </p>
            </div>

            {error && (
              <div className="flex items-start gap-2 rounded-md border border-rust/40 bg-rust/5 p-2.5 text-xs text-rust">
                <TriangleAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <Button type="submit" disabled={busy || !repo.trim()} className="w-full">
              {busy ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Indexing — chunking &amp; embedding…
                </>
              ) : (
                "Index repository"
              )}
            </Button>

            {busy && (
              <p className="text-center text-[11px] text-muted-foreground">
                First index embeds every chunk, so this can take a while on a large repo.
              </p>
            )}
          </form>
        </div>
      </div>
    </div>
  )
}
