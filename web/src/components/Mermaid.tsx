import { useEffect, useId, useRef, useState } from "react"
import type { Mermaid as MermaidApi } from "mermaid"
import { AlertTriangle } from "lucide-react"

// Renders Mermaid source (from wiki/diagrams.py) as SVG. mermaid is ~600kB
// and most pages have no diagram, so it's imported dynamically on first use.

let initialised = false
let mermaidPromise: Promise<MermaidApi> | null = null

function loadMermaid(): Promise<MermaidApi> {
  mermaidPromise ??= import("mermaid").then((m) => m.default)
  return mermaidPromise
}

function ensureInit(mermaid: MermaidApi, dark: boolean) {
  // mermaid.initialize is global; re-running it on theme change is how you
  // re-theme, but it must not run before the first render.
  mermaid.initialize({
    startOnLoad: false,
    securityLevel: "strict",
    theme: dark ? "dark" : "neutral",
    fontFamily: '"JetBrains Mono", ui-monospace, monospace',
    themeVariables: dark
      ? { primaryColor: "#1f2733", lineColor: "#4a5568", primaryTextColor: "#d7dde6" }
      : { primaryColor: "#eae4d6", lineColor: "#9aa3ad", primaryTextColor: "#14181f" },
  })
  initialised = true
}

export function Mermaid({ chart, className }: { chart: string; className?: string }) {
  const hostRef = useRef<HTMLDivElement>(null)
  const [error, setError] = useState<string | null>(null)
  // useId gives a stable, unique id per instance — mermaid needs one and
  // reusing ids across diagrams makes it render the wrong graph.
  const rawId = useId()
  const id = `mermaid-${rawId.replace(/[:]/g, "")}`

  useEffect(() => {
    let cancelled = false
    const source = chart.trim()
    if (!source) return

    loadMermaid()
      .then((mermaid) => {
        if (cancelled) return null
        if (!initialised) {
          ensureInit(mermaid, document.documentElement.classList.contains("dark"))
        }
        return mermaid.render(id, source)
      })
      .then((result) => {
        if (cancelled || !result || !hostRef.current) return
        hostRef.current.innerHTML = result.svg
        setError(null)
      })
      .catch((e: unknown) => {
        if (cancelled) return
        setError(e instanceof Error ? e.message : String(e))
      })

    return () => {
      cancelled = true
    }
  }, [chart, id])

  if (error) {
    return (
      <div className="rounded-lg border border-rust/40 bg-rust/5 p-3 text-xs">
        <div className="mb-2 flex items-center gap-2 font-medium text-rust">
          <AlertTriangle className="h-3.5 w-3.5" />
          Diagram failed to render
        </div>
        <pre className="overflow-x-auto whitespace-pre-wrap font-mono text-[11px] text-muted-foreground">
          {chart}
        </pre>
      </div>
    )
  }

  return (
    <div
      ref={hostRef}
      className={`mermaid-host flex justify-center overflow-x-auto rounded-lg border bg-secondary/40 p-5 ${className ?? ""}`}
    />
  )
}
