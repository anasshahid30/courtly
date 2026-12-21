# Courtly Phase 3A Business Law RAG Implementation Report

Date: 2026-12-16  
Checkout: `courtly-main-merged`

## Implementation

- Set the RAG default to the real, local `intfloat/multilingual-e5-small` ONNX CPU embedding provider. Hash embeddings remain explicit test/offline only; the seed command refuses them unless `--allow-mock` is specified.
- Kept the existing persistent SQLite vector store, hybrid search, chunking, admin controls, and reviewed PDF extraction/eligibility path.
- Added provenance fields for author, publisher, source location, publication data, license/copyright state, and processing/indexing permissions to ingestion metadata, retrieval results, the document-list API, and LLM prompt references. Unknown metadata stays unknown.
- Markdown citations now use the source H1 title. Identical content under a second file ID is reported as a duplicate rather than duplicated in the index.
- Empty or incompatible indexes report RAG as unavailable instead of suggesting retrieval is ready.
- The Evaluator now builds a bounded retrieval query from role, stage, case issues/facts, presented exhibit names, and saved student turns. Retrieved references are clearly optional educational context and cannot establish case facts or legal authority. Existing strict scoring remains transcript-only with exact saved-student evidence quotes. Judge and Opposing Counsel remain RAG-enabled; Witness remains isolated.
- Added an Ollama paired-answer/retrieval benchmark script. It uses a scratch vector store, requires genuine local E5 embeddings and loopback Ollama, saves raw paired answers and retrieval metrics, and does not invent a legal-accuracy score.

## Source/corpus findings

The checkout contains twelve synthetic educational Markdown notes and no available raw legal PDFs or verified Pakistani primary authorities. The existing `backend/courtly_rag.db` was read-only inspected: 0 documents, 0 chunks, and 0 index metadata rows. No real ingestion was performed. See [corpus inventory](COURTLY_PHASE_3A_LEGAL_CORPUS_INVENTORY.md) and [ingestion report](COURTLY_PHASE_3A_DOCUMENT_INGESTION_REPORT.md).

This is not a Pakistani-law corpus and does not support a Pakistani-law accuracy claim. No documents were fabricated or added.

## Verification

Focused backend tests: **54 passed, 1 skipped** across RAG, evaluator, PDF, and legal-inventory coverage. The complete backend suite then passed **507 tests with 1 skipped**. See [integration test results](COURTLY_PHASE_3A_RAG_INTEGRATION_TEST_RESULTS.md).

The real semantic retrieval benchmark did not run. The active Python environment lacked NumPy, ONNX Runtime, Tokenizers, and Hugging Face Hub; the pinned model was absent. Wheels were isolated to a temporary package directory, but the E5 model download was blocked with Windows `WinError 10013`. No test result is presented as real embedding or live paired Ollama evidence. See [benchmark status](COURTLY_PHASE_3A_RETRIEVAL_BENCHMARK_RESULTS.md).

## Changed files

- `backend/.env.example`
- `backend/RAG_GUIDE.md`
- `backend/app/core/evaluation.py`
- `backend/app/core/rag/config.py`
- `backend/app/core/rag/context.py`
- `backend/app/core/rag/ingestor.py`
- `backend/app/core/rag/models.py`
- `backend/app/core/rag/retrieval.py`
- `backend/app/core/rag/seed.py`
- `backend/app/core/rag/store.py`
- `backend/app/routes/rag.py`
- `backend/scripts/benchmark_rag_ollama.py`
- `backend/tests/test_rag_phase3a.py`
- `COURTLY_PHASE_3A_IMPLEMENTATION_REPORT.md`
- `COURTLY_PHASE_3A_LEGAL_CORPUS_INVENTORY.md`
- `COURTLY_PHASE_3A_DOCUMENT_INGESTION_REPORT.md`
- `COURTLY_PHASE_3A_RETRIEVAL_BENCHMARK_RESULTS.md`
- `COURTLY_PHASE_3A_RAG_INTEGRATION_TEST_RESULTS.md`
- `COURTLY_PHASE_3A_VIVA_NOTES.md`

Existing student databases, original training data, QLoRA adapter, benchmark scenarios, and Courtly Witness retrieval isolation were preserved. No training, model replacement, or student-data write was performed.

## Remaining steps for genuine RAG operation

Install the backend requirements in the intended project environment, obtain the pinned E5 files using the repository downloader, run the strict seed command, confirm `/api/v1/rag/status` reports `rag_available=true` and the expected E5 model identity, then run the paired Ollama script. Keep its scratch index separate from the application index during the benchmark. The existing notes remain synthetic; adding Pakistani authorities requires separate reviewed, rights-cleared source files.

## Phase 3A.1 execution addendum (2026-12-16)

### Verified installation and runtime state
- The active merged checkout has no backend/.venv. The active Python 3.14.7 installation has FastAPI but does not have ONNX Runtime, Tokenizers, Hugging Face Hub, or pytest installed in its global site-packages.
- A pre-existing temporary package target at %TEMP%\courtly-phase3a-site imports successfully under Python 3.14.7: numpy 2.5.5, onnxruntime 1.32.0, tokenizers 0.23.3, and huggingface_hub 2.6.0. This target was not installed into the running backend.
- The pinned model directory and the pinned Hugging Face cache snapshot are absent. No ONNX inference was possible.
- A direct Python request to the Hugging Face model API failed with WinError 10013 (socket access forbidden). WinHTTP reports direct access/no proxy. Windows firewall profile inspection was denied, so the evidence points to the restricted Codex/network execution boundary but cannot conclusively exclude an OS firewall rule. Do not disable Windows security.
- The elevated download attempt could not import the temporary Hugging Face package path and downloaded no model files.
- Port 8001 returned HTTP 200 for /health and /openapi.json. PID 41060 is Python 3.14.7. Windows denied process command-line/working-directory inspection; GET /api/v1/rag/status returned 401 without authentication. The running source/configuration and live RAG state are therefore NOT VERIFIED. No credentials were requested or used.
- The active checkout's backend/.env has Ollama configured as the LLM provider with qwen2.5:3b. RAG-specific keys are absent there, so checked-in defaults select local ONNX E5, dimension 384, and ./courtly_rag.db. With the model/dependencies absent, that source configuration is unavailable for real retrieval.
- Read-only SQLite checks found backend/courtly_rag.db integrity_check=ok and 0 documents, 0 chunks, 0 index metadata rows. No student/demo database was accessed or modified.

### Tests
The active source test file backend/tests/test_rag_phase3a.py passed: 5 passed. It ran from the active merged checkout with the already-existing sibling checkout Python 3.14.7 virtual-environment executable and isolated test files under the writable Codex visualization temp root. One initial attempt failed because pytest could not enumerate the restricted default Windows Temp directory; rerunning with a unique --basetemp passed. These are deterministic source tests, not real embedding/retrieval tests.

### Manual E5 download and inference (run in a normal PowerShell outside the restricted Codex command environment)
The pinned downloader writes only to the active checkout's backend/models/multilingual-e5-small directory. It uses the existing package target if that directory is still present:

    $Backend = 'C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged\backend'
    $Python = 'C:\Users\Hajra Shahbaz\AppData\Local\Programs\Python\Python314\python.exe'
    Set-Location -LiteralPath $Backend
    $env:PYTHONPATH = Join-Path $env:TEMP 'courtly-phase3a-site'
    & $Python -c "from huggingface_hub import snapshot_download; import onnxruntime, tokenizers, numpy; print('download dependencies import OK')"
    if ($LASTEXITCODE -ne 0) { throw 'Temporary E5 dependencies are unavailable.' }
    & $Python scripts\download_local_embedding_model.py
    if ($LASTEXITCODE -ne 0) { throw 'Pinned E5 download failed; keep RAG unavailable and report the error.' }
    Get-Item models\multilingual-e5-small\onnx\model.onnx, models\multilingual-e5-small\tokenizer.json | Select-Object FullName,Length
    Get-FileHash models\multilingual-e5-small\onnx\model.onnx -Algorithm SHA256
    & $Python -c "import asyncio; from app.core.rag.embeddings import LocalONNXEmbeddingProvider; p=LocalONNXEmbeddingProvider(r'models/multilingual-e5-small'); v=asyncio.run(p.embed_queries(['What evidence supports a claim about delayed delivery?'])); print({'provider':p.provider_name,'model':p.model_name,'dimension':p.dimension,'returned_dimensions':[len(x) for x in v]})"

If the temp package target is missing, use a unique temp target rather than installing globally:

    $PackageTarget = Join-Path $env:TEMP ('courtly-e5-packages-' + [guid]::NewGuid().ToString('N'))
    & $Python -m pip install --target $PackageTarget --only-binary=:all: numpy onnxruntime tokenizers huggingface_hub
    if ($LASTEXITCODE -ne 0) { throw 'Install failed; do not change the provider.' }
    $env:PYTHONPATH = $PackageTarget

Run these commands outside the restricted Codex shell. If normal PowerShell also reports WinError 10013, preserve the error and arrange an approved network path; do not disable the firewall. The official upstream model repository identifies the model as MIT-licensed and its ONNX file is about 470 MB, but there is no local file checksum until the pinned download completes.

### Still blocked
No official statute PDF was downloaded, no legal document was ingested, no real embedding inference or retrieval query was run, no paired Ollama benchmark was run, and live RAG application integration was not verified. Continue only after obtaining the pinned model and a reviewed, rights-cleared Pakistani-law source set.


## Phase 3A.2 verified status and corrections (2026-12-16)

**Correction to the Phase 3A.1 addendum above:** its statement that the pinned E5 ONNX model/tokenizer were missing was incorrect. The model directory is ignored by Git, so the earlier file enumeration missed it. The assets were already present in this active checkout; no download or replacement was performed in this phase.

- Pinned snapshot revision: `614241f622f53c4eeff9890bdc4f31cfecc418b3`.
- `backend/models/multilingual-e5-small/onnx/model.onnx`: 470,268,510 bytes; SHA-256 `ca456c06b3a9505ddfd9131408916dd79290368331e7d76bb621f1cba6bc8665`.
- `backend/models/multilingual-e5-small/tokenizer.json`: 17,082,730 bytes; SHA-256 `0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39`.
- Both hashes match the pinned local Hugging Face snapshot metadata. Real `LocalONNXEmbeddingProvider` CPU inference succeeded using ONNX Runtime `CPUExecutionProvider`; query and document vectors each had 384 dimensions and unit norm. Example cosine similarity was 0.802937 for a relevant delayed-delivery passage and 0.738033 for unrelated text. This is a model smoke check, not legal validation.
- The merged backend's global Python 3.14.7 environment lacks `onnxruntime`, `tokenizers`, and `huggingface_hub`. The successful inference used the already-existing sibling checkout virtual environment plus packages in `%TEMP%\courtly-phase3a-site`; it does not prove those imports are available inside the live port-8001 process. No global installation or server restart was done.
- An isolated database outside the repository was populated from the 12 existing synthetic educational notes using real E5 vectors: 12 documents, 90 chunks, 384 dimensions, 0 failed. A second seed skipped all 12 unchanged notes and left the same 90 chunks (idempotency verified). Synthetic retrieval and the paired Ollama run are recorded in the Phase 3A.2 benchmark results and isolated benchmark artifacts.
- The local Contract Act and Sale of Goods PDFs were inspected for page sequence, text extraction, printed Act/section markers, metadata, checksums, and source/permission gaps. They were **not** ingested. Their permission for copying/indexing, authoritative provenance, and current consolidated status are not established; the Sale of Goods Act portal entry is marked Under Review.
- `backend/courtly_rag.db` remains unchanged and empty (0 documents, 0 chunks, 0 metadata rows); its read-only SQLite `integrity_check` is `ok`. No student database, session, or score was accessed or modified.
- The live API's RAG status endpoint returned HTTP 401 without credentials. The backend process identity/configuration was not established, so use of the populated isolated index by Courtly's active runtime is **NOT VERIFIED**.

**Phase 3A.2 result:** the E5 model works and the existing pipeline works against an isolated synthetic corpus. This does not yet activate authentic Pakistani statutory grounding in Courtly.

## Phase 3A.3 — recovered corpus, active synthetic index, and runtime boundary (2026-12-17)

### Recovery and source eligibility

The original `courtly-main` checkout contains eight PDFs under `data/legal_sources/raw/` and an existing `data/legal_sources/processed/v1/<document_id>/` package for each: `document.md`, `pages.jsonl`, and `manifest.json`. All eight manifest `source_sha256` values match the corresponding local raw PDF. These reusable text/page extraction artifacts were retained; no PDF was re-extracted. They do not include legal-corpus chunks or E5 vectors. The old original-checkout `backend/courtly_rag.db` contains only synthetic notes and uses `mock-hash-embedding-v1`, so its vectors were not reused.

None of the eight PDFs passed the provenance, rights, jurisdiction, and currency gate for Pakistani-law retrieval:

- `37-international-business-law-and-regulations-tauseef-adeel-hassan.pdf`: publisher indicates CC BY-NC 4.0, but local copy chain and Courtly use/attribution scope remain unresolved.
- `Case Study on Selected Cases by Mr Justice Shabbir Ahmed.pdf`: mixed jurisdictions; source/copy permissions unresolved and it is a digest, not primary judgments.
- `case_studies.pdf`: source, jurisdiction, and reuse permission unresolved.
- `sale_of_goods_act-_1930-pdf.pdf`: Pakistan Code identity is catalogued, but portal review/current consolidated text and local-copy provenance/permission remain unresolved.
- `The-Company-Act-2017-updated-18.8.2022.pdf`: a 2022 copy; later schedule amendments are noted, and local bytes/current consolidation have not been reconciled.
- `The-Indian-Contract-Act-1872.pdf`: India-specific educational material, not Pakistani law; excluded from Pakistani-law retrieval.
- `THE-PARTNERSHIP-ACT-1932-adalatonline.pk_.pdf`: local source chain, currentness, and indexing permission unresolved.
- `toaz.info-business-law-by-khalid-mehmood-cheemapdf-pr_9577501ff271869bc7d376524b1c04c1.pdf`: its text prohibits database/retrieval-system storage without prior written permission; restricted and excluded.

The two additional local merged-checkout PDFs, `backend/legal sources/Contract Act, 1872.pdf` and `backend/legal sources/Sale of Goods Act, 1930.pdf`, have readable text/page sequences, but no verified download provenance or indexing permission; current consolidated status is unresolved, and the Sale of Goods entry is marked Under Review. They were not ingested. Pakistan Code listings are [Contract Act](https://pakistancode.gov.pk/alpha/LGu0xBD?action=inactive&page=1&year=1872), [Sale of Goods Act](https://pakistancode.gov.pk/english/LGu0xAD?action=inactive&alp=S&page=1), and its [FAQ](https://pakistancode.gov.pk/alpha/Rki82H.php). These catalog pages do not by themselves verify the local PDF bytes or grant Courtly indexing permission. No Pakistani statutory authority is currently in the RAG index.

### Environment and embedding verification

The merged backend has no local `.venv`; its existing startup script falls back to the pre-existing sibling `courtly-main/backend/.venv`. That environment was corrected in place to the repository-pinned compatible packages `tokenizers==0.23.3` and `huggingface_hub==2.6.0` (previous versions broke the source tokenizer API). No global packages were installed and no new environment was created. In that existing venv, `pip check` reported no broken requirements. Actual active-source E5 query and document inference used `intfloat/multilingual-e5-small` with ONNX CPU execution; both returned 384-dimensional unit-normalized vectors. The merged config check confirmed RAG enabled, `local_onnx`, the expected local model and active merged RAG DB paths, and configured Ollama `qwen2.5:3b` at `http://127.0.0.1:11434/v1` (secrets withheld).

### Persistent index and checks

Before seeding, the active merged `backend/courtly_rag.db` was integrity-checked and found empty. A SQLite backup-API backup was created outside the repository at `C:\Users\Hajra Shahbaz\.codex\visualizations\2026\12\09\01a25b50-3f45-7432-8972-397142d807b1\courtly-rag-before-seed-6a721d64b0c248f0b8934eb06991b710.sqlite`; its SHA-256 is `3A8B3240F9590060A156DB4C0CDBF79E2361E78FAAA01CFBD297CE6D8735EE48`. After indexing, the backup still passes `integrity_check`, has zero rows in all three RAG tables, and has the same hash. The active merged index passes `integrity_check=ok` and contains 12 documents, 90 chunks, and 5 index-metadata rows. All 12 are labeled `educational_synthetic` / `synthetic_educational`, `non_authoritative`, and synthetic; vectors are 384-dimensional E5 vectors with complete required source metadata. A repeat seed discovered 12 notes, skipped all 12 unchanged, and added no chunks. The original checkout index was only inspected; it was not changed.

Real semantic retrieval returned synthetic-note sections for the seven requested topic families. Examples: breach of contract → note `04_contractual_obligations`, “Contractual Obligations” (similarity 0.8396, 71.28 ms); delayed delivery → `05_breach_of_contract`, “Breach in a Freight Dispute Context” (0.8263, 34.45 ms); defective goods → `11_notice_requirements`, “Notice of Defects” (0.8338, 31.36 ms); causation → `08_causation_and_loss`, “The Causation Requirement” (0.8267, 24.60 ms); mitigation → `06_material_breach` ranked first (0.8415), while the explicitly relevant `09_mitigation_of_damages` section ranked second (0.8015, 24.91 ms). This ranking is a retrieval-quality limitation. These are synthetic teaching notes, not statute sections or legal authorities; similarity is not proof of legal correctness.

### Service tests and limits

Ten focused backend test files covering RAG, context, Judge, Counsel, Witness, evaluation retries, orchestration, and session evaluation completed with **280 passed, 1 skipped**, plus one existing Starlette deprecation warning. In isolated temporary student databases, active merged source with real loopback Ollama `qwen2.5:3b` generated and persisted Judge opening and Counsel turns; a separate early-evaluation flow produced a retrievable report with eight rubric criteria. The temporary report/database were outside the repository. Prompt capture verified that Judge/Counsel received labeled synthetic retrieval context and Evaluator received student-turn evidence instructions and quote sources. Source inspection/tests confirm Witness has no retrieval service and keeps its personal-knowledge restrictions; this phase did not perform live Witness inference. These are source/TestClient and local-inference checks, not browser verification.

Port 8001 is still served by PID 41060, identified only as global Python 3.14. The process command line, working directory, imported source path, and owner terminal could not be established with available Windows diagnostics. `/health` and `/openapi.json` return 200, while `/api/v1/rag/status` returns 401 without authentication. Therefore the active port-8001 process is **not verified** to load this checkout, the corrected venv, Ollama settings, or the populated index. No process was stopped or restarted. After stopping only that process gracefully from its owning terminal, launch the merged backend with:

```powershell
Set-Location -LiteralPath 'C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged\backend'
.\scripts\start_courtly_dev.ps1 -Port 8001
```

The script refuses an occupied port and uses the existing venv fallback; do not start a competing server. Browser verification remains blocked until runtime identity and authorized RAG-status access are established.

**Phase 3A.3 conclusion:** the existing pipeline and active merged synthetic RAG index operate with real E5 and local Qwen inference in isolated tests. Authentic Pakistani legal material remains excluded pending source/version and permission verification. No student database or hearing was modified, and no QLoRA/model training occurred.

## Phase 3A.4 bounded completion (2026-12-17)

The recovered eight extraction packages were reused; the originals and their manifests were left untouched. The two local Pakistani Act PDFs were reviewed but not indexed: Pakistan Code marks both entries Under Review, the local file bytes were not matched to an official release, and no explicit reuse/indexing permission was found. An official listing is not itself a license. The original Sale of Goods extraction also contains unrelated Partnership Act text on pages 20-21.

Only the JSSR article passed the separate noncommercial secondary-source license gate. Publisher metadata and CC BY-NC 4.0 scope were matched to the work; the local file checksum was not compared with the publisher and its acquisition chain remains unknown. It is stored as INTERNATIONAL / COMPARATIVE, secondary educational, persuasive, and non-Pakistani; training and commercial use remain restricted. It is not Pakistani legal authority.

The active `backend/courtly_rag.db` passes SQLite `integrity_check=ok`: 13 documents, 170 chunks, 5 index metadata rows. This is the preserved 12 synthetic documents / 90 chunks plus the article's 80 chunks over 11 pages. All indexed vectors inspected are `intfloat/multilingual-e5-small`, 384 dimensions. Two SQLite backup-API backups outside the repository remain valid: pre-article backup SHA-256 `1b03c7d025890d9ec50b4b68a4a52aa96219c4f3062790db536f7b8ba796e0de` (12/90); pre-layout-refresh backup SHA-256 `184e982d4271d63bbd8c1e13abc3dac4cfa5360d40ae62c23efae08162dfa516` (13/160). The root-level empty `courtly_rag.db` remains empty; active settings resolve to the backend database.

Real E5 retrieval was checked on the persistent index for breach, delayed delivery, defective goods, damages/causation, sale-of-goods duties, partnership and corporate-law topics. Results are limited to synthetic notes and the non-Pakistani article; a Pakistan-only filter returns zero. Retrieval similarity does not establish legal correctness. Exact top results and scores are in `COURTLY_PHASE_3A_RETRIEVAL_BENCHMARK_RESULTS.md`.

Focused tests: RAG/licensed-secondary tests **13 passed**. The later six-file focused run reported **228 passed, 1 skipped, 1 failed**; the failure was `test_judge_behavior_across_different_stages` on Judge repetition validation. It remains unresolved; the full suite was not rerun. No student database, session, or score was touched. No browser walkthrough, live backend identity check, or live role inference was established: health returned 200, unauthenticated RAG status returned 401, and Windows process metadata did not establish the serving checkout. Source tests show Judge, Counsel, and Evaluator retrieval hooks and no Witness RAG hook, but this is not live-runtime proof.

No Phase 3B-3D task specification was found in the active checkout. I did not invent those phase scopes; provide their acceptance criteria to continue safely.

Sources: [JSSR article](https://jssr.pk/index.php/jssr/article/view/122), [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/), [Pakistan Code Contract Act listing](https://pakistancode.gov.pk/english/LGu0xAD?action=null&alp=C&page=1), [Pakistan Code Sale of Goods listing](https://pakistancode.gov.pk/english/LGu0xAD?action=null&alp=S&page=1), [Pakistan Code FAQ](https://pakistancode.gov.pk/alpha/Rki82H.php), [SECP Acts list](https://www.secp.gov.pk/laws/acts/).
