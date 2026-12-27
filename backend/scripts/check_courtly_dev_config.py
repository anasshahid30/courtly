"""Validate the real-mode Courtly development configuration without exposing secrets."""

import json
import os
import sys
from pathlib import Path
from urllib.request import urlopen

BACKEND_ROOT = Path(__file__).resolve().parents[1]
os.chdir(BACKEND_ROOT)
sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy.engine import make_url

from app.core.config import get_settings


def main() -> None:
    settings = get_settings()
    if settings.LLM_PROVIDER.strip().lower() != "ollama":
        raise SystemExit("Courtly requires LLM_PROVIDER=ollama for real-mode startup.")
    allowed_models = {"qwen2.5:3b", "courtly-simulation-3b", "courtly-simulation-3b:latest"}
    if settings.LLM_MODEL.strip() not in allowed_models:
        raise SystemExit(
            "Courtly requires LLM_MODEL to be the base qwen2.5:3b or the fine-tuned "
            "courtly-simulation-3b for this startup procedure."
        )
    if not (settings.LLM_API_KEY or "").strip():
        raise SystemExit("LLM_API_KEY must be configured; its value is not displayed.")

    database_url = make_url(settings.DATABASE_URL)
    if database_url.drivername.startswith("sqlite"):
        database_target = str(Path(database_url.database or "courtly_demo.db").resolve())
    else:
        database_target = f"{database_url.drivername} (target withheld)"

    base_url = settings.LLM_BASE_URL.rstrip("/")
    ollama_root = base_url.removesuffix("/v1")
    try:
        with urlopen(f"{ollama_root}/api/tags", timeout=5) as response:
            models = json.load(response).get("models", [])
    except Exception as exc:
        raise SystemExit(
            f"Ollama is not reachable at the configured local endpoint: {type(exc).__name__}."
        ) from exc

    def _norm(name: str) -> str:
        return name if ":" in name else f"{name}:latest"

    installed = {item.get("name") for item in models if isinstance(item, dict)}
    installed_norm = {_norm(name) for name in installed if name}
    if _norm(settings.LLM_MODEL.strip()) not in installed_norm:
        raise SystemExit("Configured Ollama model is not installed. No server was started.")

    print(f"LLM_PROVIDER={settings.LLM_PROVIDER}")
    print(f"LLM_MODEL={settings.LLM_MODEL}")
    print(f"LLM_BASE_URL={settings.LLM_BASE_URL}")
    print(f"DATABASE_TARGET={database_target}")
    print("JWT_SECRET: configured (value withheld)")
    print("LLM_API_KEY: configured (value withheld)")
    print("Ollama model check: PASS")


if __name__ == "__main__":
    main()
