import { FileCode2, ShieldAlert, ShieldCheck } from "lucide-react"
import type { WikiPage } from "@/lib/api"
import { MarkdownView } from "@/components/MarkdownView"
import { CitationPill, SourcesRow } from "@/components/CitationPill"
import { Mermaid } from "@/components/Mermaid"
import { Badge } from "@/components/ui/badge"
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion"

// The title is shown in the header, so the leading "# <title>" heading is
// stripped here. Exported so PageToc derives ids from this same stripped
// text — feeding it the unstripped markdown would offset every anchor by one.
export function wikiPageBody(markdown: string): string {
  return markdown.replace(/^#\s+.*\n+/, "")
}

// One generated wiki page: title, a "Relevant source files" accordion, the
// prose body with inline citations, and a "Sources:" row at the end.
export function WikiPageView({
  page,
  diagram,
  showDiagram,
  pageTitles,
  onNavigate,
}: {
  page: WikiPage
  diagram?: string
  showDiagram?: boolean
  pageTitles?: string[]
  onNavigate?: (title: string) => void
}) {
  // Distinct files backing this page, for the accordion.
  const files = Array.from(new Set(page.citations.map((c) => c.file_path))).sort()

  const body = wikiPageBody(page.markdown)

  return (
    <article className="mx-auto w-full max-w-3xl px-5 py-8 sm:px-8">
      <header className="mb-5">
        <div className="mb-2 flex flex-wrap items-center gap-2">
          {page.parent && (
            <span className="font-mono text-[11px] text-muted-foreground">
              {page.parent} / {page.title}
            </span>
          )}
          {page.grounded ? (
            <Badge variant="good" className="gap-1">
              <ShieldCheck className="h-3 w-3" /> refs verified
            </Badge>
          ) : (
            <Badge variant="warn" className="gap-1">
              <ShieldAlert className="h-3 w-3" /> unverified
            </Badge>
          )}
        </div>
        <h1 className="text-3xl font-bold tracking-tight">{page.title}</h1>
      </header>

      {files.length > 0 && (
        <Accordion type="single" collapsible className="mb-6 rounded-lg border px-4">
          <AccordionItem value="sources" className="border-b-0">
            <AccordionTrigger>Relevant source files</AccordionTrigger>
            <AccordionContent>
              <div className="flex flex-wrap gap-1.5">
                {files.map((f) => (
                  <span
                    key={f}
                    className="inline-flex items-center gap-1.5 rounded border bg-secondary/70 px-2 py-1 font-mono text-[11px] text-muted-foreground"
                  >
                    <FileCode2 className="h-3 w-3 opacity-70" />
                    {f}
                  </span>
                ))}
              </div>
            </AccordionContent>
          </AccordionItem>
        </Accordion>
      )}

      {showDiagram && diagram && diagram.trim() !== "graph LR" && (
        <section className="mb-8">
          <div className="mb-2 flex items-center gap-2 text-[10px] font-semibold uppercase tracking-[0.2em] text-rust">
            <span className="inline-block h-0.5 w-4 bg-rust" />
            Module dependencies
          </div>
          <Mermaid chart={diagram} />
          <p className="mt-2 text-[11px] text-muted-foreground">
            Generated from the real import graph — every edge is an actual import, not inferred.
          </p>
        </section>
      )}

      <div className="text-[14.5px]">
        <MarkdownView
          markdown={body}
          citations={page.citations}
          pageTitles={pageTitles}
          onNavigate={onNavigate}
        />
      </div>

      <SourcesRow citations={page.citations} />
    </article>
  )
}

// Shown while /wiki is still generating, or when it produced nothing.
export function WikiEmpty({ message, hint }: { message: string; hint?: string }) {
  return (
    <div className="flex h-full items-center justify-center p-8 text-center">
      <div className="max-w-md">
        <p className="text-sm font-medium">{message}</p>
        {hint && <p className="mt-1.5 text-sm text-muted-foreground">{hint}</p>}
      </div>
    </div>
  )
}

export { CitationPill }
