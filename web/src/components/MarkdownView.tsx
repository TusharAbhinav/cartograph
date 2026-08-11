import { Children, isValidElement, type ReactNode } from "react"
import ReactMarkdown from "react-markdown"
import remarkGfm from "remark-gfm"
import { Mermaid } from "@/components/Mermaid"
import { CitationPill } from "@/components/CitationPill"
import { extractHeadings, slugify } from "@/components/PageToc"
import type { Citation } from "@/lib/api"

// Renders a wiki page/answer as markdown: ```mermaid fences become real
// diagrams, and "path/file.py:48" references become clickable CitationPills
// — but only when they match a citation the backend already verified.

// path-ish + ".ext" + ":line" with an optional "-endline"
const REF_RE = /([\w./-]+\.\w+):(\d+)(?:-(\d+))?/g
// Same shape, anchored to the whole string — for checking whether an
// inline-code span IS a ref (not just contains one, which "foo.ts:5 fn()"
// inside a code span would falsely trigger on).
const SOLE_REF_RE = /^([\w./-]+\.\w+):(\d+)(?:-(\d+))?$/

function linkify(node: ReactNode, verified: Map<string, Citation>): ReactNode {
  if (typeof node === "string") {
    if (!verified.size) return node

    const out: ReactNode[] = []
    let last = 0
    let match: RegExpExecArray | null
    REF_RE.lastIndex = 0

    while ((match = REF_RE.exec(node)) !== null) {
      const [full, file, start] = match
      // Exact file:line only — a bare-filename fallback once matched a
      // whole-file citation range, so a pill "verifying line 4" opened the
      // entire file. Unclickable is fine; confidently wrong is not.
      const citation = verified.get(`${file}:${start}`)
      if (!citation) continue // not verified — leave as plain text

      if (match.index > last) out.push(node.slice(last, match.index))
      out.push(
        <CitationPill
          key={`${full}-${match.index}`}
          citation={citation}
        />,
      )
      last = match.index + full.length
    }

    if (!out.length) return node
    if (last < node.length) out.push(node.slice(last))
    return out
  }

  if (Array.isArray(node)) {
    return Children.map(node, (child) => linkify(child, verified))
  }

  // Don't descend into elements — inline code and links keep their own text.
  return node
}

// Flatten a heading's children to plain text for slugifying into an id —
// headings may contain emphasis/code nodes, not always a single string.
function headingText(node: ReactNode): string {
  if (typeof node === "string" || typeof node === "number") return String(node)
  if (Array.isArray(node)) return node.map(headingText).join("")
  if (isValidElement(node)) {
    return headingText((node.props as { children?: ReactNode }).children)
  }
  return ""
}

// Index verified citations by "file:line" and by bare filename, so a
// reference written either way can be matched back.
function indexCitations(citations: Citation[]) {
  const map = new Map<string, Citation>()
  for (const c of citations) {
    map.set(`${c.file_path}:${c.start_line}`, c)
    const base = c.file_path.split("/").pop()
    if (base) map.set(`${base}:${c.start_line}`, c)
  }
  return map
}

// The model writes cross-page links as `[Data Layer](Data Layer)` — the page
// title as the href. Resolve an href back to a real page by title or slug.
function indexPageTitles(titles: string[]) {
  const map = new Map<string, string>()
  for (const t of titles) {
    map.set(t.toLowerCase(), t)
    map.set(slugify(t), t)
  }
  return map
}

function resolvePage(href: string | undefined, pages: Map<string, string>) {
  if (!href || !pages.size) return undefined
  if (/^(https?:|mailto:)/i.test(href)) return undefined
  const raw = decodeURIComponent(href.trim()).replace(/^[#/]+|\.md$/g, "")
  return pages.get(raw.toLowerCase()) ?? pages.get(slugify(raw))
}

export function MarkdownView({
  markdown,
  citations = [],
  pageTitles = [],
  onNavigate,
}: {
  markdown: string
  citations?: Citation[]
  pageTitles?: string[]
  onNavigate?: (title: string) => void
}) {
  const verified = indexCitations(citations)
  const pages = indexPageTitles(pageTitles)
  const withRefs = (children: ReactNode) => linkify(children, verified)

  // Heading ids must match PageToc's exactly (including de-duplication), so
  // this consumes PageToc's own ordered list instead of re-slugifying here.
  const idQueue = extractHeadings(markdown).map((h) => h.id)
  let headingIndex = 0
  const nextHeadingId = (text: string) =>
    idQueue[headingIndex++] ?? slugify(text)

  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm]}
      components={{
        // ids must match PageToc's slugify() so the TOC can scroll to them.
        h1: ({ children }) => (
          <h1
            id={nextHeadingId(headingText(children))}
            className="mb-3 mt-8 scroll-mt-24 text-2xl font-bold tracking-tight first:mt-0"
          >
            {children}
          </h1>
        ),
        h2: ({ children }) => (
          <h2
            id={nextHeadingId(headingText(children))}
            className="mb-3 mt-8 scroll-mt-24 border-b pb-1.5 text-xl font-semibold tracking-tight"
          >
            {children}
          </h2>
        ),
        h3: ({ children }) => (
          <h3
            id={nextHeadingId(headingText(children))}
            className="mb-2 mt-6 scroll-mt-24 text-base font-semibold tracking-tight"
          >
            {children}
          </h3>
        ),
        h4: ({ children }) => (
          <h4
            id={nextHeadingId(headingText(children))}
            className="mb-2 mt-5 scroll-mt-24 text-sm font-semibold tracking-tight"
          >
            {children}
          </h4>
        ),
        p: ({ children }) => (
          <p className="mb-4 leading-7 text-foreground/90">{withRefs(children)}</p>
        ),
        ul: ({ children }) => (
          <ul className="mb-4 ml-5 list-disc space-y-1.5 leading-7 marker:text-muted-foreground">
            {children}
          </ul>
        ),
        ol: ({ children }) => (
          <ol className="mb-4 ml-5 list-decimal space-y-1.5 leading-7 marker:text-muted-foreground">
            {children}
          </ol>
        ),
        li: ({ children }) => <li className="text-foreground/90">{withRefs(children)}</li>,
        a: ({ href, children }) => {
          const target = resolvePage(href, pages)
          if (target && onNavigate) {
            return (
              <button
                type="button"
                onClick={() => onNavigate(target)}
                className="font-medium text-primary underline decoration-primary/40 underline-offset-2 hover:decoration-primary"
              >
                {children}
              </button>
            )
          }
          // A cross-page link we can't resolve to a real page would render as
          // a dead relative link, so strip it back to plain text instead.
          if (!href || (!/^(https?:|mailto:|#)/i.test(href) && !target)) {
            return <span className="font-medium text-foreground/90">{children}</span>
          }
          return (
            <a
              href={href}
              target="_blank"
              rel="noreferrer"
              className="font-medium text-primary underline decoration-primary/40 underline-offset-2 hover:decoration-primary"
            >
              {children}
            </a>
          )
        },
        blockquote: ({ children }) => (
          <blockquote className="mb-4 border-l-2 border-cyan/50 bg-accent/40 py-1 pl-4 italic text-muted-foreground">
            {children}
          </blockquote>
        ),
        table: ({ children }) => (
          <div className="mb-4 overflow-x-auto rounded-lg border">
            <table className="w-full text-sm">{children}</table>
          </div>
        ),
        thead: ({ children }) => <thead className="bg-secondary/60">{children}</thead>,
        th: ({ children }) => (
          <th className="border-b px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-muted-foreground">
            {children}
          </th>
        ),
        td: ({ children }) => (
          <td className="border-b px-3 py-2 align-top">{withRefs(children)}</td>
        ),
        code: ({ className, children, ...props }) => {
          const lang = /language-(\w+)/.exec(className ?? "")?.[1]
          const text = String(children).replace(/\n$/, "")

          if (lang === "mermaid") return <Mermaid chart={text} className="my-5" />

          // Fenced block (has a language, or contains newlines).
          if (lang || text.includes("\n")) {
            return (
              <div className="my-4 overflow-x-auto rounded-lg border bg-code">
                {lang && (
                  <div className="border-b border-code-foreground/10 px-4 py-1.5 font-mono text-[10px] uppercase tracking-widest text-code-foreground/40">
                    {lang}
                  </div>
                )}
                <pre className="p-4">
                  <code className="font-mono text-[12.5px] leading-relaxed text-code-foreground/90">
                    {text}
                  </code>
                </pre>
              </div>
            )
          }

          // The model often backticks a citation ref like `file.ts:42`; if
          // the entire span is a bare file:line matching a real citation,
          // render the pill instead of a plain code box.
          const soleRef = SOLE_REF_RE.exec(text.trim())
          if (soleRef) {
            const [, file, start] = soleRef
            const citation = verified.get(`${file}:${start}`)
            if (citation) return <CitationPill citation={citation} />
          }

          // Deliberately not styled like CitationPill — a box now means one
          // thing (an openable source); a bare identifier is just tinted text.
          return (
            <code
              className="rounded-[3px] bg-muted/50 px-[0.25em] py-[0.05em] font-mono text-[0.86em] text-foreground/80"
              {...props}
            >
              {children}
            </code>
          )
        },
        pre: ({ children }) => {
          // `code` already renders the block chrome; passing through avoids
          // a <pre> inside a <pre>.
          const only = Children.toArray(children)[0]
          return isValidElement(only) ? <>{children}</> : <pre>{children}</pre>
        },
        hr: () => <hr className="my-6 border-border" />,
      }}
    >
      {markdown}
    </ReactMarkdown>
  )
}
