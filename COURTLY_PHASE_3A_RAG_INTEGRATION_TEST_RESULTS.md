# Courtly Phase 3A RAG Integration Test Results

Date: 2026-12-16

## Automated tests

Focused command, from `backend/`:

```powershell
$env:PYTHONPYCACHEPREFIX = Join-Path $env:TEMP 'courtly-phase3a-pycache'
$env:PYTHONDONTWRITEBYTECODE = '1'
$base = Join-Path $env:TEMP 'courtly-phase3a-pytest'
..\..\courtly-main\backend\.venv\Scripts\python.exe -m pytest -p no:cacheprovider --basetemp $base tests/test_rag_phase3a.py tests/test_evaluation_retry.py tests/test_rag.py tests/test_legal_pdf.py tests/test_legal_inventory.py
```

Result: **54 passed, 1 skipped** (55 collected). Two existing Starlette deprecation warnings were emitted. The first run exposed fake-context fixtures that lacked optional case/session objects after evaluator retrieval was added; the evaluator now handles those test/custom contexts without failing. The final focused run passed.

The complete backend suite was also run with a fresh temporary SQLite database, a test-only JWT signing key, `LLM_PROVIDER=mock`, bytecode/cache output redirected to `%TEMP%`, and no pytest cache provider. Result: **507 passed, 1 skipped** in 128.52 seconds, with eight existing Starlette deprecation warnings. No demo or production database was used.

Full-suite command shape used from `backend/` (the GUIDs were generated for that run and are not credentials):

```powershell
$testDb = Join-Path $env:TEMP ('courtly-phase3a-full-' + [guid]::NewGuid().ToString('N') + '.sqlite')
$env:DATABASE_URL = 'sqlite:///' + $testDb.Replace('\','/')
$env:LLM_PROVIDER = 'mock'
$env:JWT_SECRET = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
$env:PYTHONPYCACHEPREFIX = Join-Path $env:TEMP 'courtly-phase3a-pycache'
$env:PYTHONDONTWRITEBYTECODE = '1'
$base = Join-Path $env:TEMP ('courtly-phase3a-pytest-full-' + [guid]::NewGuid().ToString('N'))
..\..\courtly-main\backend\.venv\Scripts\python.exe -m pytest -p no:cacheprovider --basetemp $base -q
```

Coverage includes ingestion idempotency and duplicate-content detection, Markdown title/provenance, safe empty-index status, PDF review/permission workflow, API authorization and persistence, Judge/Counsel retrieval context, Witness isolation, evaluator retrieval query/context, transcript-only quote enforcement, evaluator repair, and fail-closed malformed score handling.

The integration tests use explicitly injected mock embeddings and mock/fake LLM clients for determinism. They do **not** establish real E5 inference, a real persistent index, live Ollama paired generation, or Pakistani-law accuracy. The real E5 benchmark is blocked as documented in `COURTLY_PHASE_3A_RETRIEVAL_BENCHMARK_RESULTS.md`.

## Phase 3A.1 live integration status (2026-12-16)

- Read-only GET /health on port 8001: HTTP 200. GET /openapi.json: HTTP 200.
- PID 41060 is Python 3.14.7. Windows denied CIM/WMI command-line and working-directory inspection, so the active imported source checkout and complete process configuration are NOT VERIFIED.
- GET /api/v1/rag/status returned HTTP 401 without a bearer token. No token was read, requested, or used.
- Source-level backend defaults in this merged checkout select local ONNX E5, but the model and required packages are absent from the global Python 3.14 environment. The active checkout's backend/.env configures the LLM as Ollama qwen2.5:3b; this source file does not prove the live worker loaded it.
- backend/courtly_rag.db was read-only checked: integrity OK, 0 documents/chunks/metadata. No session or database write was made.
- No disposable courtroom session, E5 retrieval/injection, Judge/Counsel/Witness RAG context, or live Ollama generation was performed. Runtime integration is BLOCKED pending model/source acquisition and process identity verification.


## Phase 3A.2 runtime and persistence verification (2026-12-16)

- Local `qwen2.5:3b` was present in Ollama and was used for the isolated synthetic paired benchmark. No training, fine-tuning, or adapter use occurred.
- E5 real inference and the existing ingestion/retrieval classes worked in the isolated test environment using the sibling checkout's existing Python 3.14.7 virtual environment plus a temporary package target. The active merged checkout's global Python environment does not contain `onnxruntime`, `tokenizers`, or `huggingface_hub`; therefore the live server's usable embedding runtime is not established.
- Health and OpenAPI on port 8001 were HTTP 200 in the earlier read-only check; `/api/v1/rag/status` returned HTTP 401 without authentication. Process executable/working directory and imported module identity could not be established because Windows denied process metadata access. No token was used to bypass the endpoint.
- Source configuration in the merged checkout points to local E5 and `backend/courtly_rag.db`; this is not proof of what the live process loaded. The persistent RAG DB was only inspected read-only: integrity `ok`, documents=0, chunks=0, metadata=0. It remains empty.
- No authentic statutes were inserted, no live Judge/Counsel/Evaluator request with retrieved statutory context was sent, no Witness-isolation runtime request was performed, and no disposable Nova courtroom session was created. These are **NOT VERIFIED/BLOCKED**, not passing integration tests.
- The isolated synthetic index passed ingestion, retrieval, vector-dimension, integrity, and repeat-seed checks. These do not prove Courtly's active backend uses that index.

No application/backend source code, environment file, student database, session, transcript, score, or model file was modified for Phase 3A.2. The only report changes for Phase 3A.2 are append-only updates to the six Phase 3A reports, plus the two new raw synthetic benchmark output files noted in the benchmark report.

## Phase 3A.4 integration boundary (2026-12-17)

- Active source configuration resolves the vector index to `backend/courtly_rag.db`; local E5 inference and retrieval against it succeeded in this process, with 384D vectors.
- Source-level checks/tests show retrieval hooks for Judge, Opposing Counsel and Evaluator; Witness has no general RAG retrieval hook. This preserves the intended Witness knowledge boundary at source level only.
- The live port-8001 process could not be tied to this checkout. Read-only `/health` returned 200, `/api/v1/rag/status` returned 401 without authentication, and process executable/working directory/import path were unavailable. No token was used and no restart or inference request was made to the live app.
- Therefore active-backend use of this database, live role grounding, and browser behavior are **NOT VERIFIED**. Do not present the persistent local retrieval check or unit tests as live integration.
- Focused checks: 12 RAG/licensed-secondary tests passed. Six-file run: 228 passed, 1 skipped, 1 Judge repetition-validation failure. No full suite rerun.
