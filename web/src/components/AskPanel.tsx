import { useEffect, useRef, useState } from "react"
import {
  ArrowUp,
  Brain,
  ChevronDown,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Square,
} from "lucide-react"
import { toast } from "sonner"
import { ApiError, askStream, type AgentStep, type Citation } from "@/lib/api"
import { cn } from "@/lib/utils"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { MarkdownView } from "@/components/MarkdownView"
import { CitationPill } from "@/components/CitationPill"
import { AgentTimeline } from "@/components/AgentTimeline"

function resetTimeLabel(resetAt: string | null) {
  return resetAt ? `Resets ~${new Date(resetAt).toLocaleTimeString()}.` : undefined
}

// The grounded Q&A panel: shows the agent's trace (which tools it called)
// and the groundedness verdict + cost, not just an answer to trust blindly.

interface Turn {
  id: number
  question: string
  text: string
  steps: AgentStep[]
  citations: Citation[]
  grounded: boolean | null
  tokens: number
  cost: number
  streaming: boolean
  error: string | null
  resetAt: string | null
  usageLimit: boolean
}

const SUGGESTIONS = [
  "What does this repo do?",
  "How does indexing work?",
  "Trace the main data flow",
]

export function AskPanel({ repo }: { repo?: string }) {
  const [turns, setTurns] = useState<Turn[]>([])
  const [input, setInput] = useState("")
  const [busy, setBusy] = useState(false)
  const logRef = useRef<HTMLDivElement>(null)
  const abortRef = useRef<AbortController | null>(null)
  const nextId = useRef(0)

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight, behavior: "smooth" })
  }, [turns])

  // Don't leave a stream running if the panel unmounts mid-answer.
  useEffect(() => () => abortRef.current?.abort(), [])

  function patch(id: number, update: Partial<Turn>) {
    setTurns((prev) => prev.map((t) => (t.id === id ? { ...t, ...update } : t)))
  }

  async function submit(question: string) {
    const q = question.trim()
    if (!q || busy) return

    const id = nextId.current++
    setTurns((prev) => [
      ...prev,
      {
        id,
        question: q,
        text: "",
        steps: [],
        citations: [],
        grounded: null,
        tokens: 0,
        cost: 0,
        streaming: true,
        error: null,
        resetAt: null,
        usageLimit: false,
      },
    ])
    setInput("")
    setBusy(true)

    const controller = new AbortController()
    abortRef.current = controller

    try {
      await askStream(
        q,
        {
          onStep: (step) =>
            setTurns((prev) =>
              prev.map((t) => {
                if (t.id !== id) return t
                const at = t.steps.findIndex((s) => s.seq === step.seq)
                const steps =
                  at === -1
                    ? [...t.steps, step]
                    : t.steps.map((s, i) => (i === at ? step : s))
                return { ...t, steps }
              }),
            ),
          onToken: (text) =>
            setTurns((prev) =>
              prev.map((t) => (t.id === id ? { ...t, text: t.text + text } : t)),
            ),
          onResult: (r) =>
            patch(id, {
              grounded: r.grounded,
              citations: r.citations,
              tokens: r.tokens_used,
              cost: r.cost_usd,
            }),
          onError: (e) => {
            if (e.kind === "usage_limit") {
              toast.error("Claude usage limit reached", {
                description:
                  resetTimeLabel(e.reset_at) ??
                  "The wiki and answers resume once the window resets.",
              })
              patch(id, { usageLimit: true, resetAt: e.reset_at })
            } else {
              patch(id, { error: e.message })
            }
          },
        },
        controller.signal,
      )
    } catch (e) {
      if (controller.signal.aborted) {
        patch(id, { error: "Stopped." })
      } else if (e instanceof ApiError && e.isUsageLimit) {
        toast.error("Claude usage limit reached", {
          description: resetTimeLabel(e.resetAt) ?? "Try again once the window resets.",
        })
        patch(id, { usageLimit: true, resetAt: e.resetAt })
      } else if (e instanceof ApiError) {
        patch(id, { error: e.message })
      } else {
        patch(id, { error: e instanceof Error ? e.message : "Something went wrong." })
      }
    } finally {
      patch(id, { streaming: false })
      setBusy(false)
      abortRef.current = null
    }
  }

  return (
    <section className="flex h-full flex-col bg-card">
      <header className="flex shrink-0 items-center gap-2 border-b px-4 py-3">
        <Sparkles className="h-4 w-4 text-cyan" />
        <h2 className="text-sm font-semibold">Ask the atlas</h2>
        <Badge variant="outline" className="ml-auto font-mono text-[10px] text-cyan">
          agentic · grounded
        </Badge>
      </header>

      <div ref={logRef} className="flex-1 space-y-5 overflow-y-auto p-4">
        {turns.length === 0 && (
          <div className="space-y-3 pt-2">
            <p className="text-sm text-muted-foreground">
              Ask anything about {repo ? <span className="font-mono">{repo}</span> : "this repo"}.
              Every answer cites real <span className="font-mono text-xs">file:line</span> and
              shows how it was found.
            </p>
            <div className="flex flex-wrap gap-1.5">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  onClick={() => submit(s)}
                  className="rounded-full border bg-secondary/60 px-3 py-1 text-xs text-muted-foreground transition-colors hover:border-primary/40 hover:text-foreground"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {turns.map((turn) => (
          <TurnView key={turn.id} turn={turn} />
        ))}
      </div>

      <footer className="shrink-0 border-t p-3">
        <form
          onSubmit={(e) => {
            e.preventDefault()
            submit(input)
          }}
          className="flex items-end gap-2 rounded-lg border bg-background p-1.5 pl-3 focus-within:ring-2 focus-within:ring-ring"
        >
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              // Enter sends; Shift+Enter is a newline — the convention people
              // already expect from every other chat composer.
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault()
                submit(input)
              }
            }}
            rows={1}
            placeholder="e.g. how does incremental re-indexing decide what changed?"
            className="max-h-32 min-h-[32px] flex-1 resize-none bg-transparent py-1.5 text-sm outline-none placeholder:text-muted-foreground"
          />
          {busy ? (
            <Button
              type="button"
              size="icon"
              variant="secondary"
              onClick={() => abortRef.current?.abort()}
              title="Stop"
            >
              <Square className="h-3.5 w-3.5" />
            </Button>
          ) : (
            <Button type="submit" size="icon" disabled={!input.trim()} title="Ask">
              <ArrowUp className="h-4 w-4" />
            </Button>
          )}
        </form>
        <p className="mt-1.5 px-1 font-mono text-[10px] text-muted-foreground">
          ↵ ask · ⇧↵ newline · answers cite real file:line
        </p>
      </footer>
    </section>
  )
}

function TurnView({ turn }: { turn: Turn }) {
  const [showTrace, setShowTrace] = useState(false)
  const [showThinking, setShowThinking] = useState(false)
  const toolSteps = turn.steps.filter((s) => s.kind !== "thinking")
  const hasThinking = turn.steps.some((s) => s.kind === "thinking")

  return (
    <div className="space-y-2.5">
      <div className="ml-auto w-fit max-w-[90%] rounded-lg rounded-br-sm bg-secondary px-3 py-2 text-sm">
        {turn.question}
      </div>

      <div className="space-y-2">
        <div className="font-mono text-[10px] uppercase tracking-[0.15em] text-cyan">
          cartograph
        </div>

        {turn.usageLimit ? (
          // The alert already fired as a toast when this happened; this is
          // just enough context for anyone scrolling back through the log
          // later, so it doesn't need the same visual weight.
          <p className="text-sm text-muted-foreground">
            Paused — Claude's usage limit was reached.
            {turn.resetAt && ` Resets ~${new Date(turn.resetAt).toLocaleTimeString()}.`}
          </p>
        ) : turn.error ? (
          <div className="rounded-md border border-rust/40 bg-rust/5 p-3 text-sm text-rust">
            {turn.error}
          </div>
        ) : (
          <>
            {turn.text ? (
              <div className="text-[13.5px] [&_p]:mb-2.5 [&_p]:leading-6">
                <MarkdownView markdown={turn.text} citations={turn.citations} />
              </div>
            ) : (
              <AgentTimeline steps={turn.steps} running showThinking={showThinking} />
            )}

            {turn.citations.length > 0 && (
              <div className="flex flex-wrap gap-1.5 pt-1">
                {turn.citations.map((c, i) => (
                  <CitationPill key={`${c.file_path}-${i}`} citation={c} />
                ))}
              </div>
            )}

            {!turn.streaming && turn.grounded !== null && (
              <div className="flex flex-wrap items-center gap-2 pt-1">
                {turn.grounded ? (
                  <Badge variant="good" className="gap-1">
                    <ShieldCheck className="h-3 w-3" /> all refs verified
                  </Badge>
                ) : (
                  <Badge variant="warn" className="gap-1">
                    <ShieldAlert className="h-3 w-3" /> unverified
                  </Badge>
                )}
                {toolSteps.length > 0 && (
                  <button
                    onClick={() => setShowTrace((v) => !v)}
                    className="ml-auto flex items-center gap-1 font-mono text-[10px] text-muted-foreground hover:text-foreground"
                  >
                    <ChevronDown
                      className={cn("h-3 w-3 transition-transform", showTrace && "rotate-180")}
                    />
                    trace ({toolSteps.length})
                  </button>
                )}
              </div>
            )}

            {showTrace && (
              <div className="space-y-2 pt-1">
                <AgentTimeline steps={turn.steps} running={false} showThinking={showThinking} />
                {hasThinking && (
                  <button
                    onClick={() => setShowThinking((v) => !v)}
                    className="flex items-center gap-1 pl-1 font-mono text-[10px] text-muted-foreground hover:text-foreground"
                  >
                    <Brain className="h-3 w-3" />
                    {showThinking ? "hide reasoning" : "show reasoning"}
                  </button>
                )}
              </div>
            )}
          </>
        )}
      </div>
    </div>
  )
}
