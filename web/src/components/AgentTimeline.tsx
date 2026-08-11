import { useState } from "react"
import {
  AlertTriangle,
  Brain,
  Check,
  FileCode2,
  FileText,
  Globe,
  Loader2,
  Network,
  PenLine,
  Search,
  Sparkle,
  Target,
} from "lucide-react"
import type { AgentStep } from "@/lib/api"
import { cn } from "@/lib/utils"

const ICONS: Record<string, typeof Search> = {
  search_semantic: Search,
  find_definition: Target,
  find_references: Network,
  read_chunk: FileCode2,
  list_structure: FileText,
  submit_answer: PenLine,
  Read: FileCode2,
  Grep: Search,
  Glob: FileText,
  WebFetch: Globe,
  WebSearch: Globe,
}

function iconFor(step: AgentStep) {
  if (step.kind === "thinking") return Brain
  return ICONS[step.tool] ?? Sparkle
}

function duration(ms: number) {
  if (!ms) return null
  return ms < 1000 ? `${ms}ms` : `${(ms / 1000).toFixed(1)}s`
}

export function AgentTimeline({
  steps,
  running,
  showThinking = false,
}: {
  steps: AgentStep[]
  running: boolean
  showThinking?: boolean
}) {
  const [expanded, setExpanded] = useState<number | null>(null)
  const visible = showThinking ? steps : steps.filter((s) => s.kind !== "thinking")

  if (visible.length === 0) {
    return running ? (
      <div className="flex items-center gap-2 text-sm text-muted-foreground">
        <Loader2 className="h-3.5 w-3.5 animate-spin" />
        investigating…
      </div>
    ) : null
  }

  return (
    <ol className="relative space-y-0.5 pl-1">
      <span className="absolute bottom-3 left-[10px] top-3 w-px bg-border" aria-hidden />

      {visible.map((step) => {
        const Icon = iconFor(step)
        const active = step.status === "running"
        const failed = step.status === "error"
        const open = expanded === step.seq
        const took = duration(step.ms)

        return (
          <li key={step.seq} className="relative">
            <button
              onClick={() => setExpanded(open ? null : step.seq)}
              className="group flex w-full items-start gap-2.5 rounded-md py-1 pr-1 text-left transition-colors hover:bg-secondary/50"
            >
              <span
                className={cn(
                  "relative z-10 mt-[3px] flex h-[19px] w-[19px] shrink-0 items-center justify-center rounded-full border bg-background",
                  active && "border-cyan text-cyan",
                  failed && "border-rust text-rust",
                  !active && !failed && "text-muted-foreground",
                )}
              >
                {active ? (
                  <Loader2 className="h-3 w-3 animate-spin" />
                ) : failed ? (
                  <AlertTriangle className="h-3 w-3" />
                ) : (
                  <Icon className="h-3 w-3" />
                )}
              </span>

              <span className="min-w-0 flex-1">
                <span className="flex items-baseline gap-2">
                  <span
                    className={cn(
                      "truncate text-[12.5px] leading-5",
                      step.kind === "thinking"
                        ? "italic text-muted-foreground"
                        : active
                          ? "text-foreground"
                          : "text-foreground/85",
                    )}
                  >
                    {step.label}
                  </span>
                  {took && (
                    <span className="ml-auto shrink-0 font-mono text-[10px] text-muted-foreground opacity-0 transition-opacity group-hover:opacity-100">
                      {took}
                    </span>
                  )}
                </span>

                {step.summary && !open && (
                  <span className="block truncate font-mono text-[10.5px] leading-4 text-muted-foreground">
                    {step.summary}
                  </span>
                )}

                {open && (
                  <span className="mt-1 block space-y-1 rounded-md border bg-secondary/40 p-2">
                    <span className="block font-mono text-[10px] uppercase tracking-[0.12em] text-muted-foreground">
                      {step.tool || step.kind}
                      {took && ` · ${took}`}
                    </span>
                    {step.detail && (
                      <span className="block whitespace-pre-wrap break-words font-mono text-[10.5px] leading-relaxed text-foreground/75">
                        {step.detail}
                      </span>
                    )}
                    {step.summary && (
                      <span className="block break-words font-mono text-[10.5px] leading-relaxed text-muted-foreground">
                        → {step.summary}
                      </span>
                    )}
                    {!step.detail && !step.summary && (
                      <span className="block font-mono text-[10.5px] text-muted-foreground">
                        no details recorded
                      </span>
                    )}
                  </span>
                )}
              </span>
            </button>
          </li>
        )
      })}

      {running && !visible.some((s) => s.status === "running") && (
        <li className="relative flex items-center gap-2.5 py-1">
          <span className="relative z-10 flex h-[19px] w-[19px] shrink-0 items-center justify-center rounded-full border border-dashed bg-background">
            <Check className="h-3 w-3 text-transparent" />
          </span>
          <span className="text-[12.5px] text-muted-foreground">thinking about what to do next…</span>
        </li>
      )}
    </ol>
  )
}
