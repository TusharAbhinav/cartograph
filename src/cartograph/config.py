# src/cartograph/config.py
# Central settings (reference infra — not a module you implement).

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    voyage_api_key: str | None = None
    embed_model: str = "voyage-code-3"  

    agent_model: str = "claude-sonnet-5"

    chroma_path: str = "./.cartograph/chroma"
    collection: str = "code_chunks"

    state_path: str = "./.cartograph/state.json"   # stores last-indexed SHA, hashes

    clone_path: str = "./.cartograph/repos"


    db_path: str = "./.cartograph/cartograph.db"

    ignore_dirs: tuple[str, ...] = (
        ".git", "node_modules", "venv", ".venv", "dist", "build",
        "__pycache__", ".next", "target", "vendor", ".idea",
    )
    ignore_exts: tuple[str, ...] = (
        ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico", ".pdf",
        ".lock", ".min.js", ".map", ".woff", ".woff2", ".ttf",
    )
    max_file_kb: int = 400          

    top_k: int = 8

    agent_max_turns: int = 16
    agent_max_budget_usd: float = 1.0


settings = Settings()
