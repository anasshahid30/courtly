# Courtly Legal RAG Operations

Courtly reuses its SQLite vector store and existing Judge/Opposing Counsel integrations. Retrieved text is treated as untrusted reference material. The Witness remains outside RAG. Phase 9 extraction and local embeddings are implemented, but the eight current PDFs remain unverified and are not ingested into Pakistani-law retrieval.

## Embedding modes

| Provider | Mode | Use |
| --- | --- | --- |
| `mock` | `mock` | Deterministic tests/offline development only. It is not semantic search. |
| `local_onnx` | `local` | CPU-local multilingual E5 small (384 dimensions), no API key or inference API. |
| `openai` | `real` | Legacy external provider; do not use for the zero-cost local Phase 9 workflow. |

The configured provider, model, vector dimension, and index identity are stored and checked. Different model identities or dimensions cannot be mixed. Re-indexing with `--force` takes a SQLite backup before clearing the index. Do not point test runs at the production RAG database.

## Install and download local model

From the repository root, use the existing `.venv`:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd backend
..\.venv\Scripts\python.exe scripts\download_local_embedding_model.py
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
.\.venv\Scripts\python.exe backend\scripts\legal_inventory.py scan
.\.venv\Scripts\python.exe backend\scripts\extract_legal_pdfs.py
```

Extraction writes page-level JSONL, readable Markdown, and a manifest below `data/legal_sources/processed/v1/<document_id>/`. It preserves raw source hashes and page numbers, reports sparse pages, and uses Tesseract only when needed and installed. It does not rewrite PDFs. Tesseract 5.4.0 with English `eng` data was installed locally for review. The OCR run completed 376 page attempts with zero failures and zero low-confidence pages; eight pages remain flagged because OCR added no usable text. Review those pages visually. Checkpointing makes interrupted extraction resumable, and OCR results are reused only when the source hash, extractor version, and OCR configuration match.

Before ingestion, an authorized reviewer must verify jurisdiction, source type, authority, source provenance, copyright basis, processing permission, and status. Pakistani retrieval requires explicit Pakistan jurisdiction and verified metadata/permission. No filename-derived classification is sufficient. Foreign, unknown, unverified, or synthetic documents must remain distinctly labelled and cannot be treated as Pakistani authority. Official catalog records were used to verify statutory identity separately from local-copy provenance and current legal status. The Pakistan Code lists the Sale of Goods Act and Partnership Act as Under Review; the SECP local Companies Act compilation is from 2022 and later schedule amendments exist. The Indian Contract Act is explicitly foreign. A reviewed JSSR article carries a CC BY-NC 4.0 license, but commercial Courtly use and AI training are unresolved. The current eight files remain excluded from the Pakistani corpus.

Eligible extracted pages can be ingested by an authenticated administrator through `POST /api/v1/rag/admin/inventory/{document_id}/ingest`. The backend rechecks eligibility and source hash. User-facing search supports jurisdiction and document-type/verification filters. Search results include document ID, page, jurisdiction, type, authority, verification state, and relevance where available.

## Re-index and backup

Use only after a reviewed corpus and model configuration are ready. The current production index has not been modified by Phase 9 work. Before a model change:

1. Back up `backend/courtly_rag.db` and verify the backup opens.
2. Set the intended provider/model/dimension in `backend/.env`.
3. Re-ingest approved material with the administrative operation or seed command as appropriate.
4. Confirm status index identity/compatibility and run evaluation before enabling user traffic.

The application takes an internal SQLite backup before a forced reindex. Never delete the previous DB as a migration shortcut.

## Evaluation and tests

From repository root, with the project `.venv`:

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests\test_legal_inventory.py backend\tests\test_legal_pdf.py backend\tests\test_rag.py -q --basetemp=backend\.phase9a-test-scratch\targeted -p no:cacheprovider
.\.venv\Scripts\python.exe -m pytest backend\tests -q --basetemp=backend\.phase9a-test-scratch\full -p no:cacheprovider
```

Set `COURTLY_LOCAL_E5_MODEL_PATH` to an available model snapshot to include the local ONNX smoke test. Tests should use scratch SQLite paths; never point them at `backend/courtly_rag.db` or `backend/courtly.db`.

The fixtures verify extraction and page provenance, eligibility filtering, duplicate behavior, source filtering, and API authorization. They are engineering tests, not a human-reviewed legal accuracy evaluation. No defensible legal-accuracy percentage is available.

## Limitations and legal safety

- The available host reported an NVIDIA RTX 2050 with 4 GB VRAM and about 11.7 GB system RAM; this implementation uses CPU inference. GPU support was not tested.
- Eight OCR pages remain visually unresolved because they are blank/sparse or OCR did not improve extracted text.
- Local statutory copy provenance/current text status and some source identities remain unresolved; processing, commercial indexing, AI training, and redistribution rights are not cleared for the corpus. Zero PDFs are approved for Pakistani corpus ingestion.
- No local language model for answer generation was installed or tested. Embedding availability does not establish legal reasoning accuracy.
- Fine-tuning is not justified without rights-cleared, human-reviewed instruction examples.
- Courtly is an educational simulation and is not legal advice.
