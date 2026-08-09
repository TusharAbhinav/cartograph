import { useEffect, useState } from "react"

export type Route = "home" | "projects" | "wiki"

const ROUTES: Record<string, Route> = {
  "": "home",
  "#/": "home",
  "#/projects": "projects",
  "#/wiki": "wiki",
}

export function parseHash(hash: string): Route {
  return ROUTES[hash] ?? "home"
}

export function navigate(route: Route) {
  const next = route === "home" ? "#/" : `#/${route}`
  if (window.location.hash !== next) window.location.hash = next
  else window.scrollTo({ top: 0 })
}

export function useRoute(): Route {
  const [route, setRoute] = useState(() => parseHash(window.location.hash))

  useEffect(() => {
    function onChange() {
      setRoute(parseHash(window.location.hash))
      window.scrollTo({ top: 0 })
    }
    window.addEventListener("hashchange", onChange)
    return () => window.removeEventListener("hashchange", onChange)
  }, [])

  return route
}
