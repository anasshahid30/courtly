# Courtly backend

FastAPI service for Courtly authentication, case sessions, courtroom orchestration, evaluation, progress, subscriptions, legal retrieval, and optional audio transcription.

## Local setup (PowerShell)

From the repository root:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Configure a private, untracked `backend/.env`. `JWT_SECRET` must be a persistent random value of at least 32 characters; retain it when reusing the same database. For real local AI, configure `LLM_PROVIDER=ollama`, `LLM_API_KEY=ollama-local`, `LLM_BASE_URL=http://127.0.0.1:11434/v1`, and `LLM_MODEL=qwen2.5:3b`. Configure `DATABASE_URL` to the intended local database file. Never commit `.env` files or database files.

Use the already installed `qwen2.5:3b` model. From the merged checkout root, start the API with the guarded script:

```powershell
.\backend\scripts\start_courtly_dev.ps1
```

The script selects only this checkout's `.venv` unless `COURTLY_PYTHON` names an explicit interpreter. It checks the Python version, backend imports, runtime configuration, and port owner before starting. It leaves occupied processes alone.

API documentation: `http://127.0.0.1:8001/docs`.

## Tests and optional local models

```powershell
python -m pytest -q
```

For local semantic RAG, run `python scripts/download_local_embedding_model.py` to restore the pinned multilingual E5 Small model after installing requirements. Model files and vector databases remain local. Read [RAG_GUIDE.md](RAG_GUIDE.md) before ingesting material; the guide distinguishes synthetic notes from verified legal authority and documents corpus limitations. Faster-Whisper's `base.en` model is downloaded by its runtime when transcription is first used. The Witness is kept outside general legal RAG context.
