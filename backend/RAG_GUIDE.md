# Courtly Legal RAG Operations

Courtly reuses its SQLite vector store and existing Judge/Opposing Counsel integrations. The Evaluator receives optional educational retrieval context but scores only the persisted student transcript. Retrieved text is untrusted reference material. The Witness remains outside RAG. In the current checkout, `backend/app/data/legal_corpus/` contains twelve synthetic educational Markdown notes; no raw Pakistani-law PDFs or verified Pakistani legal authorities are present. The synthetic notes are not legal authority.

## Embedding modes

| Provider | Mode | Use |
| --- | --- | --- |
| `mock` | `mock` | Deterministic tests/offline development only. It is not semantic search. |
| `local_onnx` | `local` | CPU-local multilingual E5 small (384 dimensions), no API key or inference API. |
| `openai` | `real` | Legacy external provider; do not use for the zero-cost local Phase 9 workflow. |

The configured provider, model, vector dimension, and index identity are stored and checked. Different model identities or dimensions cannot be mixed. Re-indexing with `--force` takes a SQLite backup before clearing the index. Do not point test runs at the production RAG database.

## Install and download local model

From the repository root, use the backend virtual environment for dependency installation and model download:

```powershell
Push-Location backend
python -m pip install -r requirements.txt
python scripts\download_local_embedding_model.py
Pop-Location
```

The downloader pins the public `intfloat/multilingual-e5-small` snapshot. The model card identifies the model as MIT licensed, multilingual, 384-dimensional, and limited to 512 tokens. It is run locally with ONNX Runtime CPU execution. GPU acceleration is not currently implemented or claimed.

Configure `backend/.env`:

```env
RAG_ENABLED=true
EMBEDDING_PROVIDER=local_onnx
LOCAL_EMBEDDING_MODEL_PATH=./models/multilingual-e5-small
EMBEDDING_DIMENSION=384
VECTOR_STORE_PATH=./courtly_rag.db
RAG_HYBRID_ENABLED=true
```

With the backend working directory, check `GET /api/v1/rag/status` for `rag_mode=local`, provider/model/dimension, and index compatibility. The model provider uses `query: ` and `passage: ` prefixes and normalized mean-pooled ONNX vectors.

## Inventory, extraction, and corpus eligibility

The sole default source directory is `data/legal_sources/raw/` (relative to repository root). The scanner reports its absolute path and never silently falls back to `src/data/raw/`.

```powershell
# Repository root
Push-Location backend
python scripts\legal_inventory.py scan
python scripts\extract_legal_pdfs.py
Pop-Location
```

Extraction writes page-level JSONL, readable Markdown, and a manifest below `data/legal_sources/processed/v1/<document_id>/`. It preserves raw source hashes and page numbers, reports sparse pages, uses Tesseract only when needed and installed, and does not rewrite PDFs. Earlier repository notes describe an OCR run, but the raw PDF source tree is absent from this checkout; those notes do not establish the availability or current status of those source files. Re-scan and re-verify the actual source files before relying on any earlier extraction report.

Before ingestion, an authorized reviewer must verify jurisdiction, source type, authority, source provenance, copyright basis, processing permission, and status. Pakistani retrieval requires explicit Pakistan jurisdiction and verified metadata/permission. No filename-derived classification is sufficient. Foreign, unknown, unverified, or synthetic documents must remain distinctly labelled and cannot be treated as Pakistani authority. Historical inventory notes in this repository may describe candidate sources, but they do not substitute for the actual source files and current permissions. At this checkout, zero real PDFs are available for eligible Pakistani-law ingestion.

Eligible extracted pages can be ingested by an authenticated administrator through `POST /api/v1/rag/admin/inventory/{document_id}/ingest`. The backend rechecks eligibility and source hash. User-facing search supports jurisdiction and document-type/verification filters. Search results include document ID, page, jurisdiction, type, authority, verification state, and relevance where available.

## Re-index and backup

Use only after a reviewed corpus and model configuration are ready. The current local `backend/courtly_rag.db` was inspected read-only for Phase 3A; no ingestion was performed during that inspection. Before a model change:

1. Back up `backend/courtly_rag.db` and verify the backup opens.
2. Set the intended provider/model/dimension in `backend/.env`.
3. Re-ingest approved material with the administrative operation or seed command as appropriate.
4. Confirm status index identity/compatibility and run evaluation before enabling user traffic.

The application takes an internal SQLite backup before a forced reindex. Never delete the previous DB as a migration shortcut.

## Evaluation and tests

From repository root, with the existing adjacent project environment:

```powershell
$python = "..\courtly-main\backend\.venv\Scripts\python.exe"
$scratch = Join-Path $env:TEMP ('courtly-rag-targeted-' + [guid]::NewGuid().ToString('N'))
& $python -m pytest backend\tests\test_legal_inventory.py backend\tests\test_legal_pdf.py backend\tests\test_rag.py -q --basetemp $scratch -p no:cacheprovider
```

Set `LOCAL_EMBEDDING_MODEL_PATH` to an available model snapshot to include the local ONNX smoke test. Tests should use scratch SQLite paths; never point them at `backend/courtly_rag.db` or `backend/courtly.db`.

The fixtures verify extraction and page provenance, eligibility filtering, duplicate behavior, source filtering, and API authorization. They are engineering tests, not a human-reviewed legal accuracy evaluation. No defensible legal-accuracy percentage is available.

## Limitations and legal safety

- Embeddings use ONNX Runtime CPU execution; GPU embedding support is not implemented.
- A historical extraction note flagged eight low-information pages, but the raw PDF source tree is absent here, so those pages cannot be inspected from this checkout.
- No verified Pakistani legal source files are present. The current RAG index is empty; no PDF is eligible for Pakistani-law retrieval until the source and its provenance/permissions are reviewed.
- Local Ollama lists `qwen2.5:3b`, but a Phase 3A paired base/RAG response benchmark was not run because the pinned E5 model is unavailable. Model availability alone does not establish legal reasoning accuracy.
- Fine-tuning is not justified without rights-cleared, human-reviewed instruction examples.
- Courtly is an educational simulation and is not legal advice.
