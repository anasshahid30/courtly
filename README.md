# courtly — AI-supported courtroom practice

Courtly is an educational courtroom simulation with a Next.js frontend and a FastAPI backend. It includes five fictional commercial case dossiers, courtroom roles and stages, session evaluation, progress, subscriptions, optional speech transcription, and browser-side presentation tracking. It is a learning tool, not legal advice. Its current RAG guide documents the limits of the available legal corpus; retrieved teaching notes are not Pakistani legal authority.

## Requirements

- Node.js compatible with the version declared by the installed Next.js package.
- Python 3.12 or newer and a local Python virtual environment.
- Ollama for real local courtroom inference. The configured demonstration model is `qwen2.5:3b`.

## Start locally on Windows

Install frontend dependencies from the repository root:

```powershell
npm ci
```

In a separate terminal, prepare the backend once:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Create a local, untracked `backend/.env` containing a persistent random `JWT_SECRET` of at least 32 characters, a local `DATABASE_URL`, and the settings below. Keep `.env` private; it is ignored by Git. Do not change the secret between runs against the same database because that invalidates issued tokens.

```text
COURTLY_ENV=development
LLM_PROVIDER=ollama
LLM_API_KEY=ollama-local
LLM_BASE_URL=http://127.0.0.1:11434/v1
LLM_MODEL=qwen2.5:3b
DATABASE_URL=sqlite:///./courtly_local.db
```

Use the already installed `qwen2.5:3b` model. The backend startup script checks local Ollama configuration without starting an inference request or downloading a model. Start the backend in one terminal from the merged checkout root:

```powershell
.\backend\scripts\start_courtly_dev.ps1
```

Start the frontend in another terminal from the merged checkout root:

```powershell
.\scripts\start_courtly_frontend.ps1
```

The scripts refuse to start when their ports are occupied and print the owning process details. They do not terminate existing processes. The frontend script verifies the backend health endpoint and rejects an explicitly enabled mock mode. Open `http://127.0.0.1:3000`. The API docs are at `http://127.0.0.1:8001/docs`.

## Optional local models and assets

- The MediaPipe Face and Pose task models and attribution are included under `public/mediapipe/`. `npm ci` installs `@mediapipe/tasks-vision`; `npm run dev` and `npm run build` restore the WASM runtime files into `public/mediapipe/wasm/` from that package.
- To enable local semantic RAG embeddings, install backend requirements and run `python scripts/download_local_embedding_model.py` from `backend`. This downloads the pinned multilingual E5 Small model locally; model weights and the vector database are intentionally not committed. See [backend/RAG_GUIDE.md](backend/RAG_GUIDE.md) before ingesting legal sources.
- Faster-Whisper uses the English `base.en` model on CPU/INT8. The first transcription requires the package's model download; recordings are temporary and are not committed.

## Checks

```powershell
# Frontend, from repository root
npm.cmd run lint
node node_modules/typescript/bin/tsc --noEmit --incremental false
$tests = Get-ChildItem src -Recurse -File -Filter '*.test.mjs' | ForEach-Object FullName
node --test $tests

# Backend, from backend with its virtual environment active
python -m pytest -q
```

See [backend/README.md](backend/README.md) for backend-specific notes and [backend/RAG_GUIDE.md](backend/RAG_GUIDE.md) for retrieval setup and corpus limitations.
