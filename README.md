# cartograph

Cartograph reads a repository and writes the documentation nobody had time
to write. Every sentence links to the code it came from, so you can check
any of it in one click.

Built on the **Claude Agent SDK**: the same investigation loop that
generates every wiki page also answers ad-hoc questions, running as a real
agent — plan, call a tool, observe, decide what to look at next — over a
handful of precise navigation tools, not a single fixed-context prompt.

![Landing page](assets/landing.jpg)

## What it does

- **Generates a wiki, not a dump.** An LLM designs a page hierarchy from
  the file tree, the README, and a compact symbol map — then writes each
  page by actually investigating the code, not summarizing file names.
- **Every claim is grounded.** Citations are checked against the real
  repo before a page is shown: wrong file, wrong line range, or an
  invented symbol gets caught, not published.
- **Diagrams come from the real import/call graph**, not a guess — every
  edge in a module-dependency diagram is an import that actually exists.
- **Ask questions**, get an answer with a live tool trace and a
  groundedness verdict, so you can see how the Claude Agent SDK investigation
  got there — not just the final answer.
- **Incremental re-indexing.** After the first index, only files changed
  since the last commit get re-embedded.

## See it in action

| Wiki with citations | Verify a claim | Grounded Q&A |
|---|---|---|
| ![Wiki page](assets/wiki-page.jpg) | ![Citation dialog](assets/citation-dialog.jpg) | ![Ask panel](assets/ask-answer.jpg) |

## How it works

```
repo  →  load + ignore rules  →  structural chunking  →  embed (Chroma)
                                         ↓
                          symbol map  +  call/import graph
                                         ↓
              Claude Agent SDK investigates with 5 precise tools
                                         ↓
              grounded answer  /  planned + written + cited wiki page
```

The agent doesn't get raw filesystem access — it runs on the Claude Agent
SDK with five precise tools (semantic search, find definition, find
references, read a chunk, list structure) over a pre-built index, so it
retrieves exactly what a question needs instead of dumping context and
hoping. The same loop backs both `/ask` and wiki-page generation.

## Languages

| | Languages |
|---|---|
| **Symbols + call graph + diagrams** | Python, JavaScript, TypeScript/TSX, Go |
| **Structural chunking only** | Java, Rust, C++, C, Ruby, PHP, Kotlin, Swift, Scala |
| **Anything else** | still indexed and searchable, chunked generically |

## Running it

### Docker

```
cp .env.example .env   # set VOYAGE_API_KEY and ANTHROPIC_API_KEY
docker compose up --build
```

Open [localhost:8000](http://localhost:8000) — one container serves both
the API and the built frontend. There's no interactive Claude Code login
inside a container, so `ANTHROPIC_API_KEY` is required, not optional, for
Docker. The SQLite db, Chroma embeddings, and any repos cloned from a git
URL persist in a named volume (`cartograph-data`) across restarts.

To index a repo already on your machine rather than a git URL, bind-mount
it into the container and point `POST /index` at the mounted path — add a
line like `- ~/code:/host-code:ro` under `volumes:` in
`docker-compose.yml`, then index `/host-code/<your-repo>`.

### Without Docker

Backend:

```
pip install -r requirements.txt
cp .env.example .env   # set VOYAGE_API_KEY
uvicorn src.cartograph.api.server:app --port 8000
```

Frontend:

```
cd web
npm install
npm run dev
```

The agent runs on the Claude Agent SDK — authenticate via Claude Code, or
set `ANTHROPIC_API_KEY` in `.env` to use the Anthropic API directly.

## Stack

FastAPI · SQLite · Chroma · Voyage code embeddings · tree-sitter ·
Claude Agent SDK · React · Vite · Tailwind
