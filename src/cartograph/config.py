# src/cartograph/config.py
# Central settings (reference infra — not a module you implement).

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Voyage (indexing embeddings) — set VOYAGE_API_KEY in .env
    voyage_api_key: str | None = None
    embed_model: str = "voyage-code-3"   # code-specialized embeddings

    # Claude Agent SDK (reasoning runs on your subscription)
    # No API key needed if you're authenticated via Claude Code.
    agent_model: str = "claude-sonnet-5"

    # Vector store
    chroma_path: str = "./.cartograph/chroma"
    collection: str = "code_chunks"

    # Index bookkeeping
    state_path: str = "./.cartograph/state.json"   # stores last-indexed SHA, hashes

    # Where repos given as a git URL get cloned before they're indexed.
    clone_path: str = "./.cartograph/repos"

    # Persistence (module 19). Holds the repo registry, per-repo index state,
    # the generated wiki, and resume checkpoints — i.e. everything the
    # orchestrator used to keep only in memory.
    db_path: str = "./.cartograph/cartograph.db"

    # Ignore rules (extended by .cartographignore if present)
    ignore_dirs: tuple[str, ...] = (
        ".git", "node_modules", "venv", ".venv", "dist", "build",
        "__pycache__", ".next", "target", "vendor", ".idea",
    )
    ignore_exts: tuple[str, ...] = (
        ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico", ".pdf",
        ".lock", ".min.js", ".map", ".woff", ".woff2", ".ttf",
    )
    max_file_kb: int = 400          # skip files larger than this

    # Retrieval
    top_k: int = 8

    # Per-query resource limits — enforced natively by the Claude Agent SDK
    # (ClaudeAgentOptions.max_turns / max_budget_usd), not by our own code.
    agent_max_turns: int = 16
    agent_max_budget_usd: float = 1.0


settings = Settings()
