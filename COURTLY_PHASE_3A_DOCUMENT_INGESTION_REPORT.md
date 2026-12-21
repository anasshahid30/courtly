# Courtly Phase 3A Document Ingestion Report

Date: 2026-12-16

## Source audit

- Found 12 Markdown notes under `backend/app/data/legal_corpus/`.
- All twelve self-identify as synthetic educational material, not actual legal authority.
- No raw legal PDFs or processed legal-source tree are present in the active checkout.
- The note files do not provide named authors, publishers, publication details, or a license. Those fields must remain unknown/unverified.

## Ingestion outcome

**Real semantic ingestion was not run.** The local persistent index `backend/courtly_rag.db` was opened read-only and contained 0 documents, 0 chunks, and 0 index metadata rows. The pinned E5 model is absent from `backend/models/multilingual-e5-small/`; the existing project Python environment also lacked NumPy, ONNX Runtime, Tokenizers, and Hugging Face Hub when inspected.

The dependency wheels were downloaded and installed only into a temporary directory for investigation. Downloading the pinned public model from Hugging Face then failed with Windows `WinError 10013` (socket access denied). No embeddings were generated and no records were written to `courtly_rag.db` or any student database.

The RAG ingestion pipeline was exercised by isolated automated tests with explicit mock embeddings only. That verifies ingestion mechanics, metadata persistence, de-duplication, and route behavior; it is not real semantic ingestion and is not counted as a production corpus ingestion.

## Changes made to ingestion safety

- Production/default embedding configuration now selects the real local ONNX E5 provider; mock hash vectors are not silently selected.
- The seed command refuses unavailable embeddings and refuses mock embeddings unless `--allow-mock` is explicitly supplied for a test/offline index.
- Markdown titles use the document H1 when present.
- Content-identical files under different names are reported as duplicates instead of creating duplicate indexed documents.
- Ingestion metadata preserves author/publisher/source location, publication details, license/copyright status, and permission classifications where known.
- PDF ingestion still goes through the existing reviewed inventory, page extraction, permission checks, and page citations.

## Commands after the pinned E5 model is available

From the repository root, using the Python environment where the backend requirements are installed:

```powershell
$python = "..\courtly-main\backend\.venv\Scripts\python.exe"
& $python -m pip install -r backend\requirements.txt
Push-Location backend
$backendPython = "..\..\courtly-main\backend\.venv\Scripts\python.exe"
& $backendPython scripts\download_local_embedding_model.py
& $backendPython -m app.core.rag.seed
& $backendPython -c "from app.core.rag.config import get_rag_settings; from app.core.rag.store import get_vector_store; s=get_rag_settings(); v=get_vector_store(s.VECTOR_STORE_PATH); print({'provider':s.effective_embedding_provider,'model':s.effective_embedding_model,'available':s.is_configured,'documents':v.document_count(),'chunks':v.chunk_count()})"
Pop-Location
```

The production/default seed command does not permit mock vectors. For isolated tests only, pass an explicit scratch `--store-path` and `--allow-mock`; never direct mock embeddings to the application index.

## Phase 3A.1 actual ingestion status (2026-12-16)

- Authoritative Pakistani documents in active checkout: 0. The two priority statutes have official Pakistan Code listing records, but no local PDF was acquired. The old inventory's Sale of Goods local-file claim points to a raw directory outside this checkout and is not evidence of an active-checkout file.
- Existing synthetic educational notes: 12. They remain labelled non-authoritative and are not Pakistani law.
- Real ONNX embeddings produced: 0. The pinned E5 ONNX model and tokenizer are absent.
- Persistent backend/courtly_rag.db: read-only integrity_check=ok; documents=0; chunks=0; index metadata=0.
- Real source extraction, legal-boundary review, metadata ingestion, duplicate detection, persistence and index-integrity-after-ingest: NOT RUN because the source files, rights review and real embedding model are unavailable.
- No isolated real-vector index was created. No mock vectors were used to imply genuine semantic retrieval. No student/demo database was touched.
- Deterministic source tests passed 5/5 using explicitly injected mock components and isolated test stores; they do not validate real ingestion.


## Phase 3A.2 ingestion and model verification (2026-12-16)

**Correction to Phase 3A.1:** the local E5 ONNX model and tokenizer were present in the active checkout. They were missed by a file listing that excludes ignored model assets. No model files were downloaded or overwritten.

- Pinned snapshot: `614241f622f53c4eeff9890bdc4f31cfecc418b3`; ONNX SHA-256 `ca456c06b3a9505ddfd9131408916dd79290368331e7d76bb621f1cba6bc8665`; tokenizer SHA-256 `0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39`.
- Real CPU inference via the existing E5 provider succeeded. Returned query/document vector sizes were 384; provider was `local_onnx`, ONNX Runtime used `CPUExecutionProvider`.
- The initial real isolated seed indexed only the pre-existing synthetic educational corpus: 12 documents, 90 chunks, 0 failures, 0 duplicates. The repeat seed processed 0, skipped all 12, reported 12 duplicates/unchanged documents, and retained 90 chunks. Read-only SQLite checks: isolated DB integrity `ok`, dimensions `[384]`, model label `intfloat/multilingual-e5-small`.
- This did **not** extract/index either Pakistani statute. Both PDFs were inspected in memory, but ingestion is gated because the local copies lack verifiable source URLs/license/permission and their consolidated currentness has not been reconciled. A complete-looking PDF text layer is not proof of legal completeness or permission.
- Persistent `backend/courtly_rag.db` was not written; read-only check: integrity `ok`, 0 documents, 0 chunks, 0 metadata rows. Student databases were untouched.

The isolated seed index and all genuine-statute ingestion remain separate. Synthetic notes carry `educational_synthetic` / `synthetic_educational` provenance and must never be presented as Pakistani statutes or authority. Do not run the production seed into the persistent index with the statutes absent or rights unresolved.
