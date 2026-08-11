import { useState } from "react"
import { FileCode2, Loader2 } from "lucide-react"
import { api, type Citation, type SourceSlice } from "@/lib/api"
import { cn } from "@/lib/utils"
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog"

// A claim is followed by a small pill naming its file:line. Clicking it
// fetches that slice from GET /source so a reader can verify the claim.

function lineLabel(c: Citation) {
  return c.end_line > c.start_line ? `${c.start_line}–${c.end_line}` : `${c.start_line}`
}

function basename(path: string) {
  return path.split("/").pop() ?? path
}

export function CitationPill({
  citation,
  className,
  showPath = false,
}: {
  citation: Citation
  className?: string
  showPath?: boolean
}) {
  const [open, setOpen] = useState(false)
  const [slice, setSlice] = useState<SourceSlice | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  async function load() {
    setOpen(true)
    if (slice || loading) return
    setLoading(true)
    setError(null)
    try {
      setSlice(await api.source(citation, 3))
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load source")
    } finally {
      setLoading(false)
    }
  }

  const label = showPath ? citation.file_path : basename(citation.file_path)

  return (
    <>
      <button
        type="button"
        onClick={load}
        title={`${citation.file_path}:${lineLabel(citation)}`}
        className={cn(
          // Quiet by default, obvious on hover — full contrast on every pill
          // would stop the eye each time and make the prose unreadable.
          "mx-0.5 inline-flex max-w-full items-center gap-1 rounded border border-border/50 bg-secondary/30 px-1 py-0 align-baseline font-mono text-[10.5px] leading-normal text-muted-foreground/80 transition-colors hover:border-primary/50 hover:bg-accent hover:text-accent-foreground",
          className,
        )}
      >
        <FileCode2 className="h-2.5 w-2.5 shrink-0 opacity-50" />
        <span className="truncate">{label}</span>
        <span className="shrink-0 text-[10px] opacity-60">{lineLabel(citation)}</span>
      </button>

      <Dialog open={open} onOpenChange={setOpen}>
        {/* min-h-0 on the code panel below: without it a long file grows
            past max-h-[80vh] and gets silently clipped instead of scrolling. */}
        <DialogContent className="flex max-h-[80vh] flex-col overflow-hidden">
          <DialogHeader className="shrink-0">
            <DialogTitle className="font-mono text-sm">{citation.file_path}</DialogTitle>
            <DialogDescription className="font-mono text-xs">
              lines {lineLabel(citation)}
              {slice ? ` · showing ${slice.start_line}–${slice.end_line} of ${slice.total_lines}` : ""}
            </DialogDescription>
          </DialogHeader>

          {loading && (
            <div className="flex items-center gap-2 py-8 text-sm text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" />
              Loading source…
            </div>
          )}

          {error && (
            <div className="rounded-md border border-rust/40 bg-rust/5 p-3 text-sm text-rust">
              {error}
            </div>
          )}

          {slice && !loading && (
            <div className="min-h-0 flex-1 overflow-auto rounded-md border bg-code">
              <pre className="p-4 text-[12.5px] leading-relaxed">
                <code className="font-mono">
                  {slice.code.split("\n").map((line, i) => {
                    const lineNo = slice.start_line + i
                    // Highlight the lines the citation actually points at;
                    // the rest is the surrounding context we requested.
                    const cited =
                      lineNo >= citation.start_line && lineNo <= citation.end_line
                    return (
                      <div
                        key={lineNo}
                        className={cn(
                          "-mx-4 flex px-4",
                          cited && "bg-cyan/15 border-l-2 border-cyan",
                        )}
                      >
                        <span className="mr-4 w-10 shrink-0 select-none text-right text-[11px] text-code-foreground/30">
                          {lineNo}
                        </span>
                        <span className="whitespace-pre-wrap text-code-foreground/90">{line || " "}</span>
                      </div>
                    )
                  })}
                </code>
              </pre>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </>
  )
}

// The "Sources:" row at the end of a section.
export function SourcesRow({ citations }: { citations: Citation[] }) {
  if (!citations.length) return null
  return (
    <div className="mt-5 flex flex-wrap items-center gap-1.5 border-t pt-4">
      <span className="mr-1 text-xs font-semibold text-muted-foreground">Sources:</span>
      {citations.map((c, i) => (
        <CitationPill key={`${c.file_path}:${c.start_line}:${i}`} citation={c} showPath />
      ))}
    </div>
  )
}
