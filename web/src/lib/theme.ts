import { useEffect, useState } from "react"

export function useTheme() {
  const [dark, setDark] = useState(
    () =>
      localStorage.getItem("cartograph:theme") === "dark" ||
      (localStorage.getItem("cartograph:theme") === null &&
        (window.matchMedia?.("(prefers-color-scheme: dark)").matches ?? false)),
  )

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark)
    localStorage.setItem("cartograph:theme", dark ? "dark" : "light")
  }, [dark])

  return { dark, toggleTheme: () => setDark((v) => !v) }
}
