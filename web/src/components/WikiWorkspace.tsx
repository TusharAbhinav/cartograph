import { useCallback, useEffect, useRef, useState } from "react"
import { toast } from "sonner"
import { BookOpen, Loader2, PauseCircle, RefreshCw, X } from "lucide-react"
import { ApiError, api, type Status, type Wiki } from "@/lib/api"
import { cn } from "@/lib/utils"
import { navigate } from "@/lib/router"
import { AppHeader } from "@/components/AppHeader"
import { WikiSidebar } from "@/components/WikiSidebar"
import { WikiPageView, WikiEmpty, wikiPageBody } from "@/components/WikiPageView"
import { PageToc } from "@/components/PageToc"
import { AskPanel } from "@/components/AskPanel"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"

function resetTimeLabel(resetAt: string | null) {
  return resetAt ? `Resets ~${new Date(resetAt).toLocaleTimeString()}.` : undefined
}

type WikiState =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "ready"; wiki: Wiki }
  | { kind: "error"; message: string; resetAt: string | null; usageLimit: boolean }

export function WikiWorkspace({
  dark,
  onToggleTheme,
}: {
  dark: boolean
  onToggleTheme: () => void
}) {
  const [status, setStatus] = useState<Status | null>(null)
  const [booting, setBooting] = useState(true)
  const [wikiState, setWikiState] = useState<WikiState>({ kind: "idle" })
  const [activeTitle, setActiveTitle] = useState<string | null>(null)
  const [navOpen, setNavOpen] = useState(false)
  const [askOpen, setAskOpen] = useState(false)

  useEffect(() => {
    api
      .status()
      .then(setStatus)
      .catch(() => setStatus(null))
      .finally(() => setBooting(false))
  }, [])

  useEffect(() => {
    if (!booting && !status?.indexed) navigate("projects")
  }, [booting, status?.indexed])

  const loadWiki = useCallback(async () => {
    setWikiState({ kind: "loading" })
    try {
      const wiki = await api.wiki()
      setWikiState({ kind: "ready", wiki })
      setActiveTitle((cur) => cur ?? wiki.pages[0]?.title ?? null)
    } catch (e) {
      const err = e instanceof ApiError ? e : null
      if (err?.isUsageLimit) {
        toast.error("Claude usage limit reached", {
          description: resetTimeLabel(err.resetAt) ?? "The wiki will finish once the window resets.",
        })
      }
      setWikiState({
        kind: "error",
        message: err?.message ?? (e instanceof Error ? e.message : "Failed to build the wiki"),
        resetAt: err?.resetAt ?? null,
        usageLimit: err?.isUsageLimit ?? false,
      })
    }
  }, [])

  useEffect(() => {
    if (status?.indexed && wikiState.kind === "idle") void loadWiki()
  }, [status?.indexed, wikiState.kind, loadWiki])

  // Distinct from loadWiki/Resume: a paused build resumes on a plain GET
  // /wiki, but a build with failed_titles and no pause is treated as
  // "already built" by the backend's own cache check, so failed pages need
  // their own endpoint to be regenerated at all.
  const retryFailedPages = useCallback(async () => {
    const prev = wikiState.kind === "ready" ? wikiState.wiki : null
    setWikiState({ kind: "loading" })
    try {
      const wiki = await api.retryWiki()
      setWikiState({ kind: "ready", wiki })
    } catch (e) {
      const err = e instanceof ApiError ? e : null
      toast.error(err?.isUsageLimit ? "Claude usage limit reached" : "Retry failed", {
        description: err?.isUsageLimit
          ? (resetTimeLabel(err.resetAt) ?? "Retry once the window resets.")
          : (err?.message ?? (e instanceof Error ? e.message : "Couldn't retry the page(s).")),
      })
      // Restore whatever wiki we had rather than losing it behind a
      // blocking error screen over a failed retry attempt.
      if (prev) setWikiState({ kind: "ready", wiki: prev })
      else
        setWikiState({
          kind: "error",
          message: err?.message ?? "Retry failed",
          resetAt: err?.resetAt ?? null,
          usageLimit: err?.isUsageLimit ?? false,
        })
    }
  }, [wikiState])

  const wasPaused = useRef(false)
  useEffect(() => {
    const paused = wikiState.kind === "ready" && wikiState.wiki.paused
    if (paused && !wasPaused.current) {
      const wiki = wikiState.kind === "ready" ? wikiState.wiki : null
      toast.warning("Wiki generation paused", {
        description:
          resetTimeLabel(wiki?.resume_after ?? null) ??
          "Claude's usage limit was reached — resume once the window resets.",
      })
    }
    wasPaused.current = paused
  }, [wikiState])

  function refreshAfterRepoChange() {
    api.status().then(setStatus).catch(() => {})
    setActiveTitle(null)
    setWikiState({ kind: "idle" })
  }

  if (booting || !status?.indexed) {
    return (
      <div className="flex h-screen items-center justify-center">
        <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" />
      </div>
    )
  }

  const wiki = wikiState.kind === "ready" ? wikiState.wiki : null
  const pages = wiki?.pages ?? []
  const active = pages.find((p) => p.title === activeTitle) ?? pages[0] ?? null

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-background">
      <AppHeader
        status={status}
        dark={dark}
        onToggleTheme={onToggleTheme}
        onToggleNav={() => setNavOpen((v) => !v)}
        onToggleAsk={() => setAskOpen((v) => !v)}
        onRepoChanged={refreshAfterRepoChange}
      />

      <div className="flex min-h-0 flex-1">
        {navOpen && (
          <div
            className="fixed inset-0 z-30 bg-black/40 lg:hidden"
            onClick={() => setNavOpen(false)}
          />
        )}
        <aside
          className={cn(
            "z-40 w-[270px] shrink-0 border-r bg-secondary/30",
            "fixed inset-y-0 left-0 top-14 transition-transform lg:static lg:top-0 lg:translate-x-0",
            navOpen ? "translate-x-0" : "-translate-x-full",
          )}
        >
          <WikiSidebar
            pages={pages}
            activeTitle={active?.title ?? null}
            onSelect={(t) => {
              setActiveTitle(t)
              setNavOpen(false)
            }}
            status={status}
            failedTitles={wiki?.failed_titles}
            onRetryFailed={retryFailedPages}
          />
        </aside>

        <main className="min-w-0 flex-1 overflow-y-auto">
          {wiki?.paused && (
            <div className="flex flex-wrap items-center gap-3 border-b border-rust/30 bg-rust/5 px-5 py-2.5 text-sm">
              <PauseCircle className="h-4 w-4 shrink-0 text-rust" />
              <span>
                <span className="font-medium text-rust">Wiki paused</span> — {pages.length} of{" "}
                {wiki.planned_count} pages done. Claude's usage window was hit
                {wiki.resume_after
                  ? `; resets ~${new Date(wiki.resume_after).toLocaleTimeString()}`
                  : ""}
                .
              </span>
              <Button size="sm" variant="outline" onClick={loadWiki} className="ml-auto">
                <RefreshCw className="h-3.5 w-3.5" />
                Resume
              </Button>
            </div>
          )}

          {wikiState.kind === "loading" && <WikiLoading />}

          {wikiState.kind === "error" && (
            <div className="mx-auto max-w-lg p-8">
              <div
                className={cn(
                  "rounded-lg border p-4",
                  wikiState.usageLimit
                    ? "border-border bg-secondary/40"
                    : "border-rust/40 bg-rust/5",
                )}
              >
                <p
                  className={cn(
                    "text-sm font-medium",
                    wikiState.usageLimit ? "text-foreground" : "text-rust",
                  )}
                >
                  {wikiState.usageLimit ? "Wiki not ready yet" : "Couldn't build the wiki"}
                </p>
                <p className="mt-1 text-sm text-muted-foreground">{wikiState.message}</p>
                <Button size="sm" variant="outline" onClick={loadWiki} className="mt-3">
                  <RefreshCw className="h-3.5 w-3.5" />
                  Try again
                </Button>
              </div>
            </div>
          )}

          {wikiState.kind === "ready" && !active && (
            <WikiEmpty
              message="No wiki pages were generated."
              hint="The planner returned an empty outline. Try re-indexing, or ask a question directly."
            />
          )}

          {active && (
            <WikiPageView
              page={active}
              diagram={wiki?.diagram}
              showDiagram={!active.parent && pages[0]?.title === active.title}
              pageTitles={pages.map((p) => p.title)}
              onNavigate={setActiveTitle}
            />
          )}
        </main>

        {active && (
          <aside className="hidden w-[220px] shrink-0 overflow-y-auto py-8 pr-5 2xl:block">
            <PageToc markdown={wikiPageBody(active.markdown)} />
          </aside>
        )}

        {askOpen && (
          <div
            className="fixed inset-0 z-30 bg-black/40 xl:hidden"
            onClick={() => setAskOpen(false)}
          />
        )}
        <aside
          className={cn(
            "z-40 w-full max-w-[400px] shrink-0 border-l",
            "fixed inset-y-0 right-0 top-14 transition-transform xl:static xl:top-0 xl:translate-x-0",
            askOpen ? "translate-x-0" : "translate-x-full",
          )}
        >
          <div className="absolute right-2 top-2 xl:hidden">
            <Button variant="ghost" size="icon" onClick={() => setAskOpen(false)}>
              <X className="h-4 w-4" />
            </Button>
          </div>
          <AskPanel repo={status.repo} />
        </aside>
      </div>
    </div>
  )
}

function WikiLoading() {
  return (
    <div className="mx-auto w-full max-w-3xl px-8 py-8">
      <div className="mb-6 flex items-center gap-2 text-sm text-muted-foreground">
        <BookOpen className="h-4 w-4 animate-pulse text-cyan" />
        Generating the wiki — one grounded investigation per page…
      </div>
      <Skeleton className="mb-4 h-9 w-2/3" />
      <Skeleton className="mb-6 h-16 w-full" />
      {[...Array(5)].map((_, i) => (
        <div key={i} className="mb-3 space-y-2">
          <Skeleton className="h-4 w-full" />
          <Skeleton className="h-4 w-[92%]" />
          <Skeleton className="h-4 w-[78%]" />
        </div>
      ))}
    </div>
  )
}
