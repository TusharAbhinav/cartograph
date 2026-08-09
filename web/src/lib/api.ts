// Typed client for the cartograph FastAPI backend. Every type here mirrors
// a real backend model — if the UI wants a field, it has to exist server-side.
// In dev, vite proxies /api -> http://localhost:8000 (see vite.config.ts).

const BASE = import.meta.env.VITE_API_BASE ?? "/api"

/** src/cartograph/models.py :: Citation */
export interface Citation {
  file_path: string
  start_line: number
  end_line: number
}

/** src/cartograph/models.py :: AgentStep */
export interface AgentStep {
  seq: number
  kind: "tool" | "thinking" | "answer"
  tool: string
  label: string
  detail: string
  status: "running" | "ok" | "error"
  summary: string
  ms: number
}

/** src/cartograph/models.py :: Answer */
export interface Answer {
  text: string
  citations: Citation[]
  grounded: boolean
  tokens_used: number
  cost_usd: number
  trace: string[]
  steps: AgentStep[]
}

/** src/cartograph/ingest/remote.py :: head_commit */
export interface Commit {
  sha: string
  short_sha: string
  message: string
  author: string
  committed_at: string
  branch: string | null
  remote_url: string | null
  web_url: string | null
  commit_url: string | null
}

/** GET /status */
export interface Status {
  indexed: boolean
  repo?: string
  chunk_count?: number
  file_count?: number
  symbol_count?: number
  languages?: string[]
  wiki_ready?: boolean
  head_sha?: string | null
  indexed_at?: string | null
  commit?: Commit | null
}

/** One entry in GET /repos */
export interface RepoEntry {
  path: string
  head_sha: string | null
  indexed_at: string | null
  chunk_count: number
  commit?: Commit | null
}

/** GET /repos */
export interface RepoList {
  current: string | null
  repos: RepoEntry[]
}

/** POST /index */
export interface IndexSummary {
  repo: string
  incremental: boolean
  changed_files: string[]
  deleted_files: string[]
  full_reindex: boolean
  reason: string
  chunk_count?: number
  languages?: (string | null)[]
  sha?: string | null
  commit?: Commit | null
}

/** GET/PUT /ignore — a repo's .cartographignore */
export interface IgnoreFile {
  repo: string
  exists: boolean
  content: string
}

/** One page from Orchestrator.build_wiki */
export interface WikiPage {
  title: string
  parent: string | null
  markdown: string
  grounded: boolean
  citations: Citation[]
}

/** GET /wiki */
export interface Wiki {
  repo: string
  pages: WikiPage[]
  diagram: string
  paused: boolean
  resume_after: string | null
  failed_titles: string[]
  planned_count: number
}

/** GET /source */
export interface SourceSlice {
  file: string
  start_line: number
  end_line: number
  total_lines: number
  code: string
}

// Carries the HTTP status, so callers can tell a usage-limit lockout (429)
// apart from "nothing indexed yet" (400) apart from a real failure.
export class ApiError extends Error {
  status: number
  resetAt: string | null

  constructor(message: string, status: number, resetAt: string | null = null) {
    super(message)
    this.name = "ApiError"
    this.status = status
    this.resetAt = resetAt
  }

  get isUsageLimit() {
    return this.status === 429
  }
  get isNotIndexed() {
    return this.status === 400
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, {
      headers: { "Content-Type": "application/json" },
      ...init,
    })
  } catch {
    // fetch only rejects on network-level failure — the backend being down
    // is the overwhelmingly common cause in local dev, so say that plainly.
    throw new ApiError(
      "Can't reach the cartograph API. Is the backend running on :8000?",
      0,
    )
  }

  if (!res.ok) {
    const detail = await res.json().catch(() => null)
    const raw = detail?.detail ?? detail
    // FastAPI's `detail` is a string for simple errors and an object for the
    // usage-limit case (message + reset_at); normalise both to a message.
    const message =
      typeof raw === "string"
        ? raw
        : (raw?.message ?? `Request failed (${res.status})`)
    throw new ApiError(message, res.status, raw?.reset_at ?? null)
  }

  return res.json() as Promise<T>
}

export const api = {
  status: () => request<Status>("/status"),

  /** `ignore` writes .cartographignore before the first walk, so a big repo
   * can exclude vendored trees without paying to embed them once first. */
  index: (repo: string, incremental = true, ignore?: string) =>
    request<IndexSummary>("/index", {
      method: "POST",
      body: JSON.stringify({ repo, incremental, ...(ignore === undefined ? {} : { ignore }) }),
    }),

  ask: (question: string) =>
    request<Answer>("/ask", {
      method: "POST",
      body: JSON.stringify({ question }),
    }),

  wiki: () => request<Wiki>("/wiki"),

  ignore: (repo: string) =>
    request<IgnoreFile>(`/ignore?repo=${encodeURIComponent(repo)}`),

  saveIgnore: (repo: string, content: string) =>
    request<IgnoreFile>("/ignore", {
      method: "PUT",
      body: JSON.stringify({ repo, content }),
    }),

  repos: () => request<RepoList>("/repos"),

  /** Instant — reuses the repo's existing index, no re-embedding. Only
   * works for a repo that's been indexed before; a new path needs
   * api.index() instead. */
  switchRepo: (repo: string) =>
    request<{ repo: string; chunk_count: number; languages: string[]; sha: string | null }>(
      "/repos/switch",
      { method: "POST", body: JSON.stringify({ repo }) },
    ),

  source: (c: Citation, context = 3) =>
    request<SourceSlice>(
      `/source?file=${encodeURIComponent(c.file_path)}` +
        `&start=${c.start_line}&end=${c.end_line}&context=${context}`,
    ),
}

// Streaming ask over SSE. EventSource can't POST, so this reads the
// response body directly and parses the `event:`/`data:` frames itself.
// A step arrives twice (running, then ok/error) — upsert on `seq`.
export async function askStream(
  question: string,
  handlers: {
    onStep?: (step: AgentStep) => void
    onToken?: (text: string) => void
    onResult?: (r: Omit<Answer, "text">) => void
    onError?: (e: { kind: string; message: string; reset_at: string | null }) => void
  },
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch(`${BASE}/ask/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
    signal,
  })

  if (!res.ok || !res.body) {
    const detail = await res.json().catch(() => null)
    const raw = detail?.detail ?? detail
    const message = typeof raw === "string" ? raw : (raw?.message ?? "Stream failed")
    throw new ApiError(message, res.status, raw?.reset_at ?? null)
  }

  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ""

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += value

    // SSE frames are separated by a blank line, CRLF-CRLF or bare LF-LF
    // depending on server — split on both, or frames never match and the
    // buffer silently grows forever.
    const frames = buffer.split(/\r?\n\r?\n/)
    buffer = frames.pop() ?? ""

    for (const frame of frames) {
      let event = "message"
      const dataLines: string[] = []
      for (const line of frame.split(/\r?\n/)) {
        if (line.startsWith("event:")) event = line.slice(6).trim()
        else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim())
        // Lines starting with ":" are comments — sse-starlette's keepalive
        // pings arrive as ": ping - <ts>" and carry no data, so they fall
        // through here and are ignored.
      }
      const data = dataLines.join("\n")
      if (!data || data === "[DONE]") continue

      try {
        const parsed = JSON.parse(data)
        if (event === "step") handlers.onStep?.(parsed)
        else if (event === "token") handlers.onToken?.(parsed.text)
        else if (event === "result") handlers.onResult?.(parsed)
        else if (event === "error") handlers.onError?.(parsed)
      } catch {
        // A malformed frame shouldn't kill the whole stream.
      }
    }
  }
}
