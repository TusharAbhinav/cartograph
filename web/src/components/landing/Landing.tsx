import { useState } from "react"
import {
  ArrowRight,
  BookOpen,
  MessageSquareQuote,
  Network,
  RefreshCw,
  Search,
  ShieldCheck,
  Workflow,
} from "lucide-react"
import { navigate } from "@/lib/router"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Shot } from "@/components/landing/Shot"

const LEGEND = [
  { value: "One click to the source", label: "every sentence links to the code behind it" },
  { value: "Written for your repo", label: "the contents match your project, not a template" },
  { value: "Private code welcome", label: "works on private repos and uncommitted work" },
]

const STEPS = [
  {
    marker: "01",
    title: "Point it at a repository",
    body: "Paste a GitHub link or pick a folder on your machine. There's nothing to configure and no comments to write first.",
  },
  {
    marker: "02",
    title: "It works out the contents",
    body: "It looks around the project before writing anything, then decides which pages this codebase actually needs.",
  },
  {
    marker: "03",
    title: "It reads the code for each page",
    body: "Every page is researched on its own — it opens the files that page is about, and you can watch it happen.",
  },
  {
    marker: "04",
    title: "It checks its own work",
    body: "Each reference is confirmed against the real code before the page goes up. Anything that doesn't check out gets flagged, not published.",
  },
]

const CAPABILITIES = [
  {
    icon: BookOpen,
    title: "Documentation that fits",
    body: "Pages and sections are chosen per repository, so the contents follow your project instead of a fixed outline.",
  },
  {
    icon: MessageSquareQuote,
    title: "Every claim links to code",
    body: "Click any reference and read the exact lines the sentence was written from, without leaving the page.",
  },
  {
    icon: Search,
    title: "Ask it anything",
    body: "Ask a question in your own words and get an answer with sources — plus the list of files it opened to find them.",
  },
  {
    icon: Network,
    title: "See how it fits together",
    body: "Diagrams are drawn from the real connections between your modules, so nothing on them is a guess.",
  },
  {
    icon: RefreshCw,
    title: "Keeps up with your commits",
    body: "After you push, it refreshes only the parts of the project that changed. Minutes become seconds.",
  },
  {
    icon: Workflow,
    title: "Picks up where it left off",
    body: "Long jobs on big repositories survive interruptions and carry on from the last finished page.",
  },
]

function RepoStart() {
  const [value, setValue] = useState("")

  function start(e: React.FormEvent) {
    e.preventDefault()
    if (value.trim()) sessionStorage.setItem("cartograph:pending-repo", value.trim())
    navigate("projects")
  }

  return (
    <form onSubmit={start} className="flex w-full max-w-xl flex-col gap-2 sm:flex-row">
      <div className="relative flex-1">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
        <Input
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder="https://github.com/owner/repo  or  ./src"
          aria-label="Repository URL or local path"
          className="h-11 pl-9 font-mono text-[13px]"
        />
      </div>
      <Button type="submit" size="lg">
        Start reading
        <ArrowRight className="h-4 w-4" />
      </Button>
    </form>
  )
}

export function Landing() {
  return (
    <main>
      <section className="relative overflow-hidden">
        <div className="graticule pointer-events-none absolute inset-0" aria-hidden />

        <div className="relative mx-auto w-full max-w-6xl px-5 pb-16 pt-16 sm:px-8 sm:pt-24">
          <p
            className="rise font-mono text-[11px] uppercase tracking-[0.18em] text-muted-foreground"
            style={{ "--rise-delay": "0ms" } as React.CSSProperties}
          >
            Docs that keep up with your repo
          </p>

          <div className="mt-6 grid items-end gap-8 lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
            <h1
              className="rise max-w-3xl text-[2.6rem] font-medium leading-[1.03] tracking-[-0.035em] sm:text-6xl"
              style={{ "--rise-delay": "60ms" } as React.CSSProperties}
            >
              Find your way around
              <br />
              any codebase.
            </h1>

            <p
              className="rise text-[15px] leading-relaxed text-muted-foreground lg:pb-2"
              style={{ "--rise-delay": "120ms" } as React.CSSProperties}
            >
              cartograph reads a repository and writes the documentation nobody had time to write.
              Every sentence links to the code it came from, so you can check any of it in one
              click.
            </p>
          </div>

          <div className="rise mt-9" style={{ "--rise-delay": "180ms" } as React.CSSProperties}>
            <RepoStart />
            <div className="mt-4 flex flex-wrap items-center gap-3">
              <Button variant="outline" asChild>
                <a href="#how-it-works">See how it works</a>
              </Button>
              <span className="font-mono text-[11px] text-muted-foreground">
                a link, or a folder on your machine
              </span>
            </div>
          </div>

          <div className="rise mt-14" style={{ "--rise-delay": "260ms" } as React.CSSProperties}>
            <Shot
              src="/shots/wiki.png"
              alt="cartograph showing a generated wiki page for the arxiv-agent repository, with verified references and a linked citation"
              meta="TusharAbhinav/arxiv-agent"
              caption="A real page cartograph wrote for a real repository — badge and links included."
            />
          </div>
        </div>
      </section>

      <section className="border-y bg-secondary/25">
        <div className="mx-auto grid w-full max-w-6xl gap-8 px-5 py-10 sm:grid-cols-3 sm:px-8">
          {LEGEND.map((item) => (
            <div key={item.label} className="border-l border-cyan/40 pl-4">
              <span className="block text-[15px] font-medium tracking-tight text-foreground">
                {item.value}
              </span>
              <span className="mt-1 block text-sm leading-snug text-muted-foreground">
                {item.label}
              </span>
            </div>
          ))}
        </div>
      </section>

      <section
        id="how-it-works"
        className="mx-auto w-full max-w-6xl scroll-mt-20 px-5 py-20 sm:px-8"
      >
        <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-muted-foreground">
          How it works
        </p>
        <h2 className="mt-3 max-w-2xl text-3xl font-medium tracking-[-0.025em] sm:text-4xl">
          Four steps, and the last one is the point.
        </h2>

        <ol className="mt-12 grid gap-px overflow-hidden rounded-xl border bg-border sm:grid-cols-2">
          {STEPS.map((step) => (
            <li key={step.marker} className="bg-background p-6 sm:p-8">
              <span className="font-mono text-[11px] tracking-[0.18em] text-cyan">
                {step.marker}
              </span>
              <h3 className="mt-3 text-lg font-medium tracking-[-0.01em]">{step.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{step.body}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="border-t bg-secondary/25">
        <div className="mx-auto grid w-full max-w-6xl items-center gap-12 px-5 py-20 sm:px-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,420px)]">
          <div>
            <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-muted-foreground">
              Ask a question
            </p>
            <h2 className="mt-3 text-3xl font-medium tracking-[-0.025em] sm:text-4xl">
              Watch it look things up.
            </h2>
            <p className="mt-4 max-w-lg text-[15px] leading-relaxed text-muted-foreground">
              Ask about anything the pages don't cover and cartograph goes and reads the code
              again. You see each step as it happens — what it searched for, which files it opened,
              what it found — so the answer arrives with its homework attached rather than out of
              thin air.
            </p>
            <Button className="mt-7" onClick={() => navigate("projects")}>
              Try it on your code
              <ArrowRight className="h-4 w-4" />
            </Button>
          </div>

          <Shot
            src="/shots/timeline.png"
            alt="The Ask panel showing the agent's steps: searches it ran, files it read, and the answer it composed"
            meta="asked: how does query expansion improve retrieval?"
          />
        </div>
      </section>

      <section className="border-t">
        <div className="mx-auto w-full max-w-6xl px-5 py-20 sm:px-8">
          <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-muted-foreground">
            What you get
          </p>
          <h2 className="mt-3 max-w-2xl text-3xl font-medium tracking-[-0.025em] sm:text-4xl">
            For the codebase you inherited, not the one you wrote.
          </h2>

          <div className="mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {CAPABILITIES.map(({ icon: Icon, title, body }) => (
              <div
                key={title}
                className="rounded-xl border bg-card p-5 transition-colors hover:border-cyan/40"
              >
                <Icon className="h-4 w-4 text-cyan" />
                <h3 className="mt-4 text-[15px] font-medium">{title}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">{body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="border-t bg-secondary/25">
        <div className="mx-auto grid w-full max-w-6xl items-center gap-12 px-5 py-20 sm:px-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,420px)]">
          <div>
            <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-muted-foreground">
              Trust
            </p>
            <h2 className="mt-3 text-3xl font-medium tracking-[-0.025em] sm:text-4xl">
              A confident wrong answer is the expensive one.
            </h2>
            <p className="mt-4 max-w-lg text-[15px] leading-relaxed text-muted-foreground">
              Before anything is published, cartograph goes back and checks that every reference
              points at code that really exists and really says what the page claims. What passes
              gets the green badge. What doesn't is marked unverified instead of quietly shipped.
            </p>
            <p className="mt-3 max-w-lg text-sm leading-relaxed text-muted-foreground">
              Worth knowing where the line is: this proves the code you're pointed at is real.
              Whether the summary around it is fair is still your call — which is exactly why the
              link is always one click away.
            </p>
            <div className="mt-6 inline-flex items-center gap-2 rounded-full border border-good/40 bg-good/10 px-3 py-1.5 text-[13px] text-good">
              <ShieldCheck className="h-3.5 w-3.5" />
              all refs verified
            </div>
          </div>

          <Shot
            src="/shots/citations.png"
            alt="An answer with its source links listed underneath and an all refs verified badge"
            meta="every link opens the code"
          />
        </div>
      </section>

      <section className="border-t">
        <div className="mx-auto w-full max-w-6xl px-5 py-20 text-center sm:px-8">
          <h2 className="mx-auto max-w-2xl text-3xl font-medium tracking-[-0.03em] sm:text-4xl">
            Point it at a repository and start reading.
          </h2>
          <p className="mx-auto mt-4 max-w-xl text-[15px] leading-relaxed text-muted-foreground">
            Your project stays on your machine, and it works fine on private repositories and code
            you haven't committed yet. Only the parts a page needs are sent to the AI models that
            read and search them — nothing else leaves.
          </p>
          <Button size="lg" className="mt-8" onClick={() => navigate("projects")}>
            Index a repository
            <ArrowRight className="h-4 w-4" />
          </Button>
        </div>
      </section>

      <footer className="border-t">
        <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-5 py-8 sm:px-8">
          <span className="text-sm font-medium">cartograph</span>
          <span className="font-mono text-[11px] text-muted-foreground">
            docs that keep up with your repo
          </span>
          <a
            href="#/projects"
            onClick={() => navigate("projects")}
            className="ml-auto text-sm text-muted-foreground transition-colors hover:text-foreground"
          >
            My projects
          </a>
        </div>
      </footer>
    </main>
  )
}
