import { Moon, Sun } from "lucide-react"
import { cn } from "@/lib/utils"
import { navigate, type Route } from "@/lib/router"
import { Button } from "@/components/ui/button"
import { Logo } from "@/components/Logo"

const LINKS: { route: Exclude<Route, "wiki">; label: string }[] = [
  { route: "home", label: "Home" },
  { route: "projects", label: "My projects" },
]

export function SiteNav({
  active,
  dark,
  onToggleTheme,
}: {
  active: Route
  dark: boolean
  onToggleTheme: () => void
}) {
  return (
    <header className="sticky top-0 z-40 border-b border-border/70 bg-background/80 backdrop-blur-md">
      <div className="mx-auto flex h-16 w-full max-w-6xl items-center gap-6 px-5 sm:px-8">
        <a
          href="#/"
          onClick={() => navigate("home")}
          className="rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background"
        >
          <Logo />
        </a>

        <nav className="flex items-center gap-1" aria-label="Main">
          {LINKS.map(({ route, label }) => {
            const current = active === route
            return (
              <a
                key={route}
                href={route === "home" ? "#/" : `#/${route}`}
                onClick={() => navigate(route)}
                aria-current={current ? "page" : undefined}
                className={cn(
                  "relative rounded-md px-3 py-2 text-sm transition-colors",
                  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  current
                    ? "font-medium text-foreground"
                    : "text-muted-foreground hover:text-foreground",
                )}
              >
                {label}
                {current && <span className="absolute inset-x-3 -bottom-[13px] h-px bg-cyan" />}
              </a>
            )
          })}
        </nav>

        <div className="ml-auto flex items-center gap-2">
          <Button
            variant="ghost"
            size="icon"
            onClick={onToggleTheme}
            aria-label={dark ? "Switch to light theme" : "Switch to dark theme"}
          >
            {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </Button>
          {active !== "projects" && (
            <Button size="sm" onClick={() => navigate("projects")} className="hidden sm:inline-flex">
              Index a repository
            </Button>
          )}
        </div>
      </div>
    </header>
  )
}
