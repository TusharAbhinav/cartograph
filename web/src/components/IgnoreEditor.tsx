import { useEffect, useState } from "react"
import { Check, Loader2 } from "lucide-react"
import { ApiError, api } from "@/lib/api"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"

const PLACEHOLDER = `# one entry per line, relative to the repo root
# globs (* ? [) match at any depth

*.test.ts
**/__snapshots__/*
docs/generated
vendor`

export function IgnoreEditor({
  repo,
  label,
  onClose,
}: {
  repo: string
  label?: string
  onClose: () => void
}) {
  const [content, setContent] = useState("")
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    setLoading(true)
    api
      .ignore(repo)
      .then((r) => live && setContent(r.content))
      .catch((e) => live && setError(e instanceof ApiError ? e.message : "Could not read the file"))
      .finally(() => live && setLoading(false))
    return () => {
      live = false
    }
  }, [repo])

  async function save() {
    setSaving(true)
    setError(null)
    try {
      await api.saveIgnore(repo, content)
      setSaved(true)
      setTimeout(() => setSaved(false), 2000)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not save the file")
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog open onOpenChange={(next) => !next && onClose()}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle className="font-mono text-[15px]">.cartographignore</DialogTitle>
          <DialogDescription>
            {label ? <span className="font-mono text-foreground/70">{label}</span> : repo}
            {" — "}
            files matched here are skipped next time this repo is indexed. Saving does not
            re-index on its own.
          </DialogDescription>
        </DialogHeader>

        {loading ? (
          <div className="flex items-center gap-2 py-8 text-sm text-muted-foreground">
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
            Reading…
          </div>
        ) : (
          <textarea
            value={content}
            onChange={(e) => setContent(e.target.value)}
            placeholder={PLACEHOLDER}
            spellCheck={false}
            rows={12}
            autoFocus
            className="w-full resize-y rounded-md border bg-secondary/30 p-3 font-mono text-[12px] leading-relaxed outline-none focus-visible:ring-2 focus-visible:ring-ring"
          />
        )}

        {error && <p className="text-[13px] text-rust">{error}</p>}

        <DialogFooter className="sm:items-center sm:justify-between">
          <span className="font-mono text-[11px] text-muted-foreground">
            saving an empty file deletes it
          </span>
          <div className="flex items-center gap-2">
            <Button variant="outline" size="sm" onClick={onClose}>
              Close
            </Button>
            <Button size="sm" onClick={save} disabled={saving || loading}>
              {saving ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  Saving…
                </>
              ) : saved ? (
                <>
                  <Check className="h-3.5 w-3.5" />
                  Saved
                </>
              ) : (
                "Save"
              )}
            </Button>
          </div>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
