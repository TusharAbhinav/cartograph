import { Moon, PanelLeft, Sun, MessageSquare } from "lucide-react"
import type { Status } from "@/lib/api"
import { navigate } from "@/lib/router"
import { Button } from "@/components/ui/button"
import { Logo } from "@/components/Logo"
import { RepoSwitcher } from "@/components/RepoSwitcher"

// Plain, theme-consistent top bar — matches the page instead of a
// permanently-dark toolbar bolted onto a light page.
export function AppHeader({
  status,
  dark,
  onToggleTheme,
  onToggleNav,
  onToggleAsk,
  onRepoChanged,
}: {
  status: Status | null
  dark: boolean
  onToggleTheme: () => void
  onToggleNav: () => void
  onToggleAsk: () => void
  onRepoChanged: (repo: string) => void
}) {
  return (
    <header className="z-20 flex h-14 shrink-0 items-center gap-3 border-b bg-background px-3 sm:px-4">
      <Button
        variant="ghost"
        size="icon"
        onClick={onToggleNav}
        className="lg:hidden"
        aria-label="Toggle navigation"
      >
        <PanelLeft className="h-4 w-4" />
      </Button>

      <a href="#/" onClick={() => navigate("home")} className="shrink-0">
        <Logo />
      </a>

      <nav className="hidden items-center gap-1 md:flex" aria-label="Main">
        <a
          href="#/"
          onClick={() => navigate("home")}
          className="rounded-md px-2.5 py-1.5 text-sm text-muted-foreground transition-colors hover:text-foreground"
        >
          Home
        </a>
        <a
          href="#/projects"
          onClick={() => navigate("projects")}
          className="rounded-md px-2.5 py-1.5 text-sm text-muted-foreground transition-colors hover:text-foreground"
        >
          My projects
        </a>
      </nav>

      <RepoSwitcher
        currentRepo={status?.indexed ? (status.repo ?? null) : null}
        onSwitched={onRepoChanged}
        onIndexed={onRepoChanged}
      />

      <div className="ml-auto flex items-center gap-1">
        <Button variant="ghost" size="icon" onClick={onToggleTheme} aria-label="Toggle theme">
          {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
        </Button>
        <Button
          variant="ghost"
          size="icon"
          onClick={onToggleAsk}
          className="xl:hidden"
          aria-label="Toggle ask panel"
        >
          <MessageSquare className="h-4 w-4" />
        </Button>
      </div>
    </header>
  )
}
