import { useEffect, useMemo, useState } from "react"
import { cn } from "@/lib/utils"

// The "On this page" column. Headings are parsed from the markdown, not
// the DOM, so the list is available on first paint, not after layout.

export interface Heading {
  depth: number
  text: string
  id: string
}

export function slugify(text: string) {
  return text
    .toLowerCase()
    .replace(/[^\w\s-]/g, "")
    .trim()
    .replace(/\s+/g, "-")
}

export function extractHeadings(markdown: string): Heading[] {
  const out: Heading[] = []
  const seen = new Map<string, number>()
  let inFence = false

  for (const line of markdown.split("\n")) {
    // Headings inside a code fence are code, not structure.
    if (line.trimStart().startsWith("```")) {
      inFence = !inFence
      continue
    }
    if (inFence) continue

    const m = /^(#{1,4})\s+(.*)$/.exec(line)
    if (!m) continue
    const text = m[2].replace(/[*_`]/g, "").trim()
    if (!text) continue

    // Repeated heading text is normal (a "# <title>" plus a "## <title>"
    // section both slugify the same); suffix duplicates instead of colliding.
    const base = slugify(text)
    const n = seen.get(base) ?? 0
    seen.set(base, n + 1)
    out.push({ depth: m[1].length, text, id: n === 0 ? base : `${base}-${n + 1}` })
  }
  return out
}

export function PageToc({ markdown }: { markdown: string }) {
  const headings = useMemo(() => extractHeadings(markdown), [markdown])
  const [activeId, setActiveId] = useState<string | null>(null)

  useEffect(() => {
    if (!headings.length) return

    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((e) => e.isIntersecting)
          .sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)
        if (visible[0]) setActiveId(visible[0].target.id)
      },
      // Bias the "active" band toward the top of the viewport so the
      // highlighted entry matches what the reader is actually looking at.
      { rootMargin: "-80px 0px -70% 0px", threshold: 0 },
    )

    for (const h of headings) {
      const el = document.getElementById(h.id)
      if (el) observer.observe(el)
    }
    return () => observer.disconnect()
  }, [headings])

  if (headings.length < 2) return null

  return (
    <div className="sticky top-4">
      <div className="mb-2 text-[10px] font-semibold uppercase tracking-[0.15em] text-muted-foreground">
        On this page
      </div>
      <ul className="space-y-0.5 border-l">
        {headings.map((h) => (
          <li key={h.id}>
            <a
              href={`#${h.id}`}
              onClick={(e) => {
                e.preventDefault()
                document.getElementById(h.id)?.scrollIntoView({ behavior: "smooth", block: "start" })
              }}
              className={cn(
                "-ml-px block border-l py-1 pl-3 text-[12.5px] leading-snug transition-colors",
                h.depth >= 3 && "pl-6",
                activeId === h.id
                  ? "border-cyan font-medium text-foreground"
                  : "border-transparent text-muted-foreground hover:text-foreground",
              )}
            >
              {h.text}
            </a>
          </li>
        ))}
      </ul>
    </div>
  )
}
