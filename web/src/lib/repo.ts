import type { Commit } from "@/lib/api"

export function repoName(path: string, commit?: Commit | null): string {
  if (commit?.web_url) {
    const parts = commit.web_url.replace(/\/+$/, "").split("/")
    return parts.slice(-2).join("/")
  }
  return path.replace(/\/+$/, "").split("/").pop() || path
}

export function formatDate(iso: string | null | undefined): string | null {
  if (!iso) return null
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return null
  return date.toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  })
}

export function lastIndexedLabel(
  indexedAt: string | null | undefined,
  commit?: Commit | null,
): string | null {
  const date = formatDate(indexedAt)
  const sha = commit?.short_sha
  if (date && sha) return `Last indexed ${date} (${sha})`
  if (date) return `Last indexed ${date}`
  if (sha) return `Indexed at ${sha}`
  return null
}
