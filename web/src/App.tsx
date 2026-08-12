import { useRoute } from "@/lib/router"
import { useTheme } from "@/lib/theme"
import { SiteNav } from "@/components/SiteNav"
import { Landing } from "@/components/landing/Landing"
import { ProjectsPage } from "@/components/ProjectsPage"
import { WikiWorkspace } from "@/components/WikiWorkspace"
import { Toaster } from "@/components/ui/sonner"

export default function App() {
  const route = useRoute()
  const { dark, toggleTheme } = useTheme()

  return (
    <>
      {route === "wiki" ? (
        <WikiWorkspace dark={dark} onToggleTheme={toggleTheme} />
      ) : (
        <div className="min-h-screen bg-background">
          <SiteNav active={route} dark={dark} onToggleTheme={toggleTheme} />
          {route === "home" ? <Landing /> : <ProjectsPage />}
        </div>
      )}
      <Toaster theme={dark ? "dark" : "light"} />
    </>
  )
}
