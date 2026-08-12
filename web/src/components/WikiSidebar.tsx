import { AlertCircle, GitCommitHorizontal, RefreshCw, ShieldCheck, ShieldAlert } from "lucide-react"
import type { Status, WikiPage } from "@/lib/api"
import { cn } from "@/lib/utils"
import { lastIndexedLabel, repoName } from "@/lib/repo"
import { Button } from "@/components/ui/button"

interface Props {
  pages: WikiPage[]
  activeTitle: string | null
  onSelect: (title: string) => void
  status: Status | null
  failedTitles?: string[]
  onRetryFailed?: () => void
}

export function WikiSidebar({
  pages,
  activeTitle,
  onSelect,
  status,
  failedTitles = [],
  onRetryFailed,
}: Props) {
  const titles = new Set(pages.map((p) => p.title))
  const childrenOf = (title: string) => pages.filter((p) => p.parent === title)

  // Roots = no parent, OR a parent that isn't in this page set (e.g. that
  // page failed to generate). Either way this page must surface at the top
  // level, or it — and everything nested under it — vanishes from nav.
  const roots = pages.filter((p) => !p.parent || !titles.has(p.parent))

  // The planner can nest arbitrarily deep, so this walks the actual tree
  // instead of assuming root -> one level of children. `ancestors` guards
  // against a cycle in model-produced parent references.
  function renderTree(page: WikiPage, depth: number, ancestors: Set<string>) {
    const cyclical = ancestors.has(page.title)
    const kids = cyclical ? [] : childrenOf(page.title)
    return (
      <div key={page.title}>
        <NavRow
          page={page}
          active={activeTitle === page.title}
          onSelect={onSelect}
          level={depth}
        />
        {kids.map((child) => renderTree(child, depth + 1, new Set(ancestors).add(page.title)))}
      </div>
    )
  }

  return (
    <nav className="flex h-full flex-col">
      <div className="space-y-1 border-b px-4 py-3 text-[11px] leading-tight text-muted-foreground">
        {status?.indexed ? (
          <>
            <div className="truncate font-mono text-foreground" title={status.repo}>
              {repoName(status.repo ?? "", status.commit)}
            </div>
            <div>
              {status.file_count} files · {status.chunk_count} chunks
            </div>
            {lastIndexedLabel(status.indexed_at, status.commit) && (
              <div>{lastIndexedLabel(status.indexed_at, status.commit)}</div>
            )}
            {status.commit && (
              <a
                href={status.commit.commit_url ?? undefined}
                target="_blank"
                rel="noreferrer"
                className={cn(
                  "flex items-start gap-1.5 pt-1",
                  status.commit.commit_url && "transition-colors hover:text-cyan",
                )}
              >
                <GitCommitHorizontal className="mt-px h-3 w-3 shrink-0 text-cyan" />
                <span className="line-clamp-2">{status.commit.message}</span>
              </a>
            )}
          </>
        ) : (
          <span>Not indexed</span>
        )}
      </div>

      <div className="flex-1 overflow-y-auto px-2 pb-6 pt-2">
        {roots.map((page) => renderTree(page, 0, new Set()))}

        {failedTitles.length > 0 && (
          <div className="mt-4 rounded-md border border-rust/30 bg-rust/5 p-2.5">
            <div className="mb-1 flex items-center gap-1.5 text-[11px] font-semibold text-rust">
              <AlertCircle className="h-3 w-3" />
              {failedTitles.length} page{failedTitles.length > 1 ? "s" : ""} failed
            </div>
            <ul className="space-y-0.5 text-[11px] text-muted-foreground">
              {failedTitles.map((t) => (
                <li key={t} className="truncate" title={t}>
                  {t}
                </li>
              ))}
            </ul>
            {onRetryFailed && (
              <Button
                size="sm"
                variant="outline"
                onClick={onRetryFailed}
                className="mt-2 h-7 w-full gap-1.5 text-[11px]"
              >
                <RefreshCw className="h-3 w-3" />
                Retry failed page{failedTitles.length > 1 ? "s" : ""}
              </Button>
            )}
          </div>
        )}
      </div>
    </nav>
  )
}

function NavRow({
  page,
  active,
  onSelect,
  level,
}: {
  page: WikiPage
  active: boolean
  onSelect: (t: string) => void
  level: number
}) {
  return (
    <button
      type="button"
      onClick={() => onSelect(page.title)}
      style={level > 0 ? { paddingLeft: `${10 + level * 14}px` } : undefined}
      className={cn(
        "group flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-[13px] transition-colors",
        level > 0 && "text-[12.5px]",
        active
          ? "bg-secondary font-semibold text-foreground"
          : "text-muted-foreground hover:bg-secondary/60 hover:text-foreground",
      )}
    >
      <span className="min-w-0 flex-1 truncate">{page.title}</span>
      {/* Groundedness is per page (module 08). An ungrounded page still
          renders, but it's marked rather than quietly presented as verified. */}
      {page.grounded ? (
        <ShieldCheck className="h-3 w-3 shrink-0 text-good opacity-0 transition-opacity group-hover:opacity-70" />
      ) : (
        <ShieldAlert className="h-3 w-3 shrink-0 text-rust" />
      )}
    </button>
  )
}
