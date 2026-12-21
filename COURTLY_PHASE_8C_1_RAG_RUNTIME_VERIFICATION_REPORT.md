# Courtly Phase 8C.1 — RAG Runtime Verification Report

**Checkout:** `courtly-main-merged`
**Date:** 2026-12-21
**Status:** **IMPLEMENTED — RUNTIME VERIFIED; FULL ACCEPTANCE PENDING**
**Data safety:** No legal source, extracted corpus, persistent vector row, student record, model, or training dataset was changed. Runtime integration used a disposable application database and a disposable SQLite backup of the vector index. The configured student database and vector store were opened read-only for final integrity checks.

## Outcome

Courtly now distinguishes retrieval success, a valid empty result, an unavailable provider, a timeout, a retrieval exception, and a context-formatting failure. The old fail-open warning printed only `str(exc)`; a Python `TimeoutError` has an empty string, which explains the historical log ending at `stage 0:` without a cause. The wrapper’s timeout path was reproduced in an isolated regression test. The historical request did not retain an exception type or stack, so its exact old exception cannot be proven after the fact. A cold local E5 query had previously measured 4.46 seconds against the old five-second limit, making a timeout under normal startup variance the strongest explanation.

The default retrieval timeout is now 10 seconds. The default score threshold is 0.70, calibrated on the current educational index to retain the tested commercial-law paraphrases and reject three unrelated queries. The lexical tokenizer no longer lets the generic word “form” falsely match “formation.” The live current stage-zero probe completed real local retrieval in about 3.0 seconds, injected the formatted context into the Judge/Counsel prompt path, called real Ollama, and saved courtroom turns.

## Root cause and correction

The fail-open message originates in `retrieve_prompt_rag_context`, which wraps `LegalRetrievalService.search()` in `asyncio.wait_for()`. Its old warning interpolated the exception message but not the exception class. A timeout therefore looked like an unexplained empty exception. The prior 4.46-second cold E5 measurement was too close to the configured five-second cap for a first request under variable startup or CPU load.

The old stage-zero request cannot be replayed with its original query, process state, or stack trace. The evidence does rule out a missing local model, wrong active model path, incompatible vector dimensions, and a corrupt current index: the intended local ONNX model is present, all stored vectors are valid 384D E5 vectors, and real application retrieval succeeded.

Corrections made:

- Raised the bounded default from 5 to 10 seconds to leave measured cold E5 startup headroom while retaining fail-open continuation.
- Added safe, query-free diagnostics with a status, exception class, stage, elapsed time, result count, source document IDs, scores, and whether formatted context is ready for prompt injection. Raw query text, student transcript, exception message, credentials, and source passages are not logged.
- Added role-level `context_injected` diagnostics after Judge, Opposing Counsel, and Evaluator prompt construction, with source count or context length only.
- Kept a valid no-result response separate from retrieval failure and provider unavailability.
- Put context formatting inside the fail-open boundary so a formatter exception cannot break a hearing.
- Restricted `GET /api/v1/rag/status` to administrators; ordinary student and guest requests receive 403.
- Raised the default combined relevance threshold from 0.30 to 0.70 and excluded the generic lexical token `form` from BM25 matching. The reviewed existing corpus and vector rows were not changed.

## Current runtime and vector index

The authoritative backend environment is `backend/.venv` using Python 3.12.10. Effective runtime settings use `local_onnx`, `intfloat/multilingual-e5-small`, and the merged checkout’s `backend/models/multilingual-e5-small` model directory (`onnx/model.onnx` and `tokenizer.json` present). The active vector store is `backend/courtly_rag.db`.

| Check | Result |
| --- | ---: |
| Indexed documents | 13 |
| Stored chunks | 170 |
| Synthetic educational documents/chunks | 12 / 90 |
| International comparative article/chunks | 1 / 80 |
| Stored dimensions across all vectors | 384 / 384 |
| Stored model identity | `intfloat/multilingual-e5-small` / `local_onnx` |
| Non-finite or non-unit vectors | 0 |
| SQLite integrity / foreign-key violations | `ok` / 0 |

The implementation prefixes queries with `query: ` and indexed passages with `passage: `. Tokenization truncates at 512 tokens. ONNX output uses attention-mask mean pooling followed by L2 normalization. Similarity is the existing 0.75 cosine plus 0.25 BM25 blend; the runtime retrieves at most three deduplicated documents for the courtroom helper. The formatted reference section is bounded by the existing passage and context character limits and labels synthetic, foreign, and unverified material.

### Retrieval benchmark

The expected document groups below were written before the run. Retrieval used real E5 inference, the persistent index’s disposable copy, hybrid search, top three, document deduplication, and the new 0.70 threshold. A “target hit” means at least one expected document ID appeared in the top three. It is a small retrieval coverage check, not a legal-accuracy score or complete precision/recall evaluation.

| Synthetic commercial-law query | Retrieved IDs with scores | Target hit |
| --- | --- | ---: |
| Offer and acceptance / formation | `02_offer_and_acceptance` 0.8483; `01_contract_formation` 0.8410; `12_documentary_evidence` 0.7822 | Yes |
| Delayed supplier delivery | `09_mitigation_of_damages` 0.8042; `05_breach_of_contract` 0.8033; `11_notice_requirements` 0.8024 | Yes |
| Commercial consequences of breach | `06_material_breach` 0.8433; `08_causation_and_loss` 0.8049; `07_contractual_damages` 0.8020 | Yes |
| Causation versus amount of loss | `08_causation_and_loss` 0.8854; `06_material_breach` 0.8477; `07_contractual_damages` 0.8402 | Yes |
| Mitigation after breach | `09_mitigation_of_damages` 0.8442; `06_material_breach` 0.8118; `07_contractual_damages` 0.8031 | Yes |
| Damaged goods and evidence | `07_contractual_damages` 0.8149; `05_breach_of_contract` 0.7825; `11_notice_requirements` 0.7611 | Yes |
| Delivery records and damage timing | `12_documentary_evidence` 0.8165; `11_notice_requirements` 0.7990; `07_contractual_damages` 0.7949 | Yes |
| Written contractual notice | `10_force_majeure` 0.8079; `11_notice_requirements` 0.8058; `12_documentary_evidence` 0.7814 | Yes |

The target appeared in all 8 of 8 queries. Ranking is not perfect: mitigation led the delayed-delivery query, and force majeure led the notice query. The one-word lexical trap “volcanoes form” and unrelated planetary-orbit and bread-baking questions returned no results after the threshold/token correction. A Pakistan-only query returned zero results, as expected: no verified Pakistani primary-law document is indexed. Warm query latency was 32–47 ms in this run; the first cold query took 3.19 seconds.

## Legal source inventory and limitations

The current index remains 12 synthetic teaching notes plus the indexed international article. The notes are expressly non-authoritative. They are not Pakistani statutes, case law, or legal advice.

The preserved `data/legal_sources/inventory_report.json` lists eight recovered PDFs, but its saved `raw_directory` points into the adjacent older `courtly-main` checkout. This phase was restricted to `courtly-main-merged`; that external raw directory was not opened or copied. Inside the merged checkout, `data/legal_sources/raw/` and `data/legal_sources/processed/` are absent. The OCR review package and its page images/checklists remain present. The inventory report’s `present_on_disk=true` flags are therefore not proof that the PDFs are present in the authoritative checkout.

| Source family | Merged checkout / index status | Reuse and grounding status |
| --- | --- | --- |
| Contract Act, 1872 | Not in the current eight-row inventory; no current merged raw PDF; 0 indexed documents/chunks. Phase 3A.4 previously records a readable 65-page local copy, which is not independently available in this checkout now. | Obtain the exact source file, provenance/hash, current official text, and indexing/reproduction permission before ingestion. |
| Sale of Goods Act, 1930 | Inventory lists a 21-page Pakistan statute reproduction; 0 indexed documents/chunks. The merged raw PDF is absent. Phase 3A.4 records a package with unrelated Partnership Act text on pages 20–21. | Source identity, current consolidated text, permissions, page isolation, and qualified legal review remain unresolved. Pakistan Code availability/“Under Review” status is not a reuse grant. |
| International Business Law and Regulations (JSSR) | 80 chunks are currently indexed as secondary international/comparative material. | Index metadata records CC BY-NC 4.0 attribution and noncommercial restrictions. Local binary acquisition chain remains unknown; commercial use and training are restricted, and suitability for Courtly’s exact use needs rights-holder confirmation. Do not label it Pakistani law. |
| Selected-cases compilation and `case_studies.pdf` | 0 indexed. Preserved OCR review assets include page-level decisions for six blank vector-background pages in `case_studies.pdf`. | Jurisdiction, source chain, right holder, and RAG permissions remain unknown; not verified primary case law. |
| Companies Act 2017 / 2022 consolidation | 0 indexed. | The stored inventory says the local 2022 text is not reconciled to later updates; current official consolidation and rights clearance are needed. |
| Indian Contract Act extract | 0 indexed. | India-specific and not Pakistani law; source/reuse clearance also remains unresolved. |
| Partnership Act 1932 | 0 indexed. | Pakistan candidate, but source provenance, currentness, and indexing permission remain unresolved. |
| Business Law by Cheema | 0 indexed. | Prior audit records a restriction against database/retrieval storage without prior written permission. Keep excluded until written permission covers the intended uses. |

The active index’s JSSR metadata says `VERIFIED_NONCOMMERCIAL` for ingestion, processing, and indexing, while the preserved Phase 9M rights audit records its local acquisition chain and exact intended RAG use as unresolved. This mismatch is retained as a limitation; this report does not turn index metadata into a legal clearance finding. Do not index any additional PDF until the required source, rights, and currentness review is complete.

## Real role integration and paired Ollama benchmark

The local Ollama service was available at `127.0.0.1:11434` and `qwen2.5:3b` was used for generation; no mock responses or new model downloads were used. The paired run used Courtly’s actual Judge and Opposing Counsel prompt builders, the same synthetic case facts, the same student utterance, temperature 0, and a 160-token cap. Each pair differed only by whether the genuinely retrieved, source-labelled educational context was passed to the role prompt.

| Role / arm | Prompt tokens reported by Ollama | Completion tokens | Generation time |
| --- | ---: | ---: | ---: |
| Judge, without RAG | 894 | 106 | 12.32 s |
| Judge, with RAG | 1,544 | 79 | 2.47 s |
| Opposing Counsel, without RAG | 2,018 | 90 | 3.17 s |
| Opposing Counsel, with RAG | 2,668 | 95 | 3.15 s |

The retrieved section added 650 reported prompt tokens in each role pair. The Judge response without RAG broadly listed cause, timing, and extent of loss; with RAG it explicitly separated causation and the extent of loss. Both Counsel responses challenged the causal link; the RAG response also referred to the evidentiary record. This is an observable prompt/output difference, not proof of legal improvement. The Judge’s first no-RAG call was likely affected by model warm-up, so the generation times do not show that RAG made generation faster. No legal-accuracy score was assigned.

Separate real application-path evidence used a temporary FastAPI application database and a disposable copy of `courtly_rag.db`. Stage zero emitted:

```text
Courtroom RAG retrieval status=success stage=0 mode=local result_count=3
document_ids=('06_material_breach', '05_breach_of_contract', '01_contract_formation')
scores=(0.863, 0.8062, 0.798) context_ready=true context_chars=3461 latency_ms=3039
```

The local Ollama HTTP requests returned 200. A synthetic hearing began, one student argument triggered Opposing Counsel and Judge responses, and the disposable database contained four saved turns. Evidence insertion returned 201 twice and a duplicate retry returned 200 with two saved exhibits. This validates the bounded actual route/service path, not an externally hosted HTTP server, browser session, or completed six-stage hearing.

On the final instrumented route run, the Judge prompt logged `context_injected=true source_count=3` immediately after stage-zero context retrieval, and the Opposing Counsel prompt logged the same. Their E5 retrievals took about 3.0 seconds cold and 59 ms warm. The final run’s `/orchestrate` requests took 15.27 seconds to begin and 11.44 seconds for the argument turn; these totals include multiple model calls and are not RAG-only latency.

### Role boundaries

- Judge and Opposing Counsel receive retrieved source-labelled context. Synthetic notes are clearly marked and the prompt warns against treating unverified or foreign material as Pakistani authority.
- Witness remains without a general RAG retrieval hook, preserving personal-knowledge isolation.
- Client consultation continues to use its assigned case knowledge; its service explicitly excludes RAG.
- Evaluator retrieval remains supplementary only. Existing evaluator regressions verify that retrieved material cannot become student score evidence; the evaluator still assesses saved student participation.

## Tests and error checks

| Check | Result |
| --- | ---: |
| Focused Phase 8C.1 + RAG, Judge, Counsel, and evaluator regressions | **273 passed, 1 skipped, 0 failed** |
| Final full backend suite after all changes | **646 passed, 1 skipped, 0 failed** in 117.22 seconds |
| Ruff on changed backend implementation and tests | **Passed** |
| Python compile check on changed Python files | **Passed** |
| `git diff --check` | **Passed**; Git emitted existing LF-to-CRLF conversion notices |
| `backend/courtly_demo.db` integrity / foreign keys | **ok / 0 violations** |
| `backend/courtly_rag.db` integrity / foreign keys | **ok / 0 violations**; 13 documents / 170 chunks |
| TypeScript / frontend tests | **Not applicable**; no frontend files changed |
| Real E5 / real Ollama | **Verified separately** above; pytest used its normal isolated/mock test configuration |

The backend suite reported seven Starlette/FastAPI deprecation warnings for existing `HTTP_422_UNPROCESSABLE_ENTITY` usage; there were no test failures. A focused regression verifies that guests receive 403 from the runtime status endpoint while an administrator can read it. Timeout, generic exception, no results, unavailable service, and context-formatting failures have separate tests.

## Remaining defects and acceptance limits

1. The exact exception type from the historical stage-zero log is no longer recoverable. The old warning erased it; the timeout diagnosis is strongly supported by the empty `TimeoutError` message and prior cold-start timing, but cannot be stated as a captured historical stack trace.
2. Retrieval ranking has known tangential results: delayed delivery and notice queries include their intended source but rank another note first. The 0.70 threshold was tested on a small synthetic set; expand with independently reviewed paraphrases before using it as a general confidence measure.
3. The current index has no verified Pakistani primary law. Similarity is not legal truth, and the 8/8 retrieval check only measures expected source presence in this synthetic corpus.
4. The merged checkout’s legal inventory points at a raw source directory outside this checkout. Current raw PDFs and processed extraction text need to be restored or the inventory path corrected through the owner’s authorized source process before source-level revalidation. No external checkout files were read or changed.
5. The paired model run was four bounded generations, not a human legal review. The real hearing probe covered stage zero and one argument, not the full six-stage session, and no browser console/network panel was available in this task.

**Acceptance:** Current E5 retrieval, actual Judge/Counsel context injection, real Ollama generation, and disposable database persistence were verified. RAG runtime repair is accepted for this bounded path. Full Phase 8C.1 acceptance remains pending legal source availability/clearance, expanded retrieval relevance review, and full browser/six-stage acceptance.

## Manual verification instructions

From the merged checkout, run the backend in one PowerShell terminal:

```powershell
Set-Location "C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged\backend"
.\scripts\start_courtly_dev.ps1 -Port 8001 -Reload
```

Confirm that the local Ollama service is running and `qwen2.5:3b` is installed (`ollama list`). Sign in as an administrator and request `GET /api/v1/rag/status`; ordinary guest/student access is intentionally denied. Start a disposable Level 1 hearing and submit an opening argument mentioning delay, causation, or mitigation. Inspect backend logs for `status=success`, source IDs, scores, `context_ready=true`, and latency. Submit an unrelated query in a controlled RAG search to confirm it returns no passages. Do not paste a real student transcript into logs or the benchmark.

Then start the frontend in a second PowerShell terminal:

```powershell
Set-Location "C:\Users\Hajra Shahbaz\Documents\comsocks\4th Semester\AI\courtly-main\courtly-main-merged"
npm.cmd run dev
```

Browser-verify login, one full hearing, the real Judge/Counsel responses, persistence after refresh, and console/network behavior. This report did not claim those browser checks were completed.

## University viva: beginner explanation

| Topic | English | Roman Urdu |
| --- | --- | --- |
| RAG | Retrieval-Augmented Generation first searches saved reference passages, then gives selected passages to the language model with the question. | RAG pehle saved reference passages dhoondta hai, phir selected passages aur sawal language model ko deta hai. |
| Embeddings | An embedding is a list of numbers that represents the meaning of text so similar ideas can be compared. | Embedding numbers ki aik list hoti hai jo text ka matlab represent karti hai, taa-ke milte julte ideas compare ho saken. |
| Multilingual E5 | E5 is the text-embedding model Courtly uses. It gets a `query:` prefix for searches and a `passage:` prefix for stored text. | E5 Courtly ka text-embedding model hai. Search ke liye `query:` aur saved text ke liye `passage:` prefix lagta hai. |
| ONNX Runtime | ONNX Runtime executes the saved embedding model locally on the CPU; it does not need a cloud embedding API. | ONNX Runtime saved embedding model ko local CPU par chalata hai; cloud embedding API zaroori nahi hoti. |
| Chunking | Long documents are divided into smaller overlapping passages so the system can retrieve a focused section. | Lambi documents ko chhotay aur kuch overlap walay passages mein baanta jata hai taa-ke focused hissa mil sake. |
| Vector database | Courtly stores each passage, its source metadata, and its embedding in SQLite. | Courtly har passage, us ka source metadata, aur embedding SQLite mein save karta hai. |
| Cosine similarity | Cosine similarity compares the direction of two vectors; a larger value means the model considers their meanings closer, not that a legal statement is true. | Cosine similarity do vectors ki direction compare karti hai; bara score matlab model ko meaning qareeb lagta hai, yeh qanooni sach hone ka proof nahi. |
| Semantic search | Semantic search can find a relevant passage when the question uses different words from the source. | Semantic search aisa passage dhoond sakti hai jab sawal aur source mein mukhtalif alfaaz hon magar matlab milta ho. |
| Context injection | The retrieved passages are added to the Judge or Counsel prompt with source labels and instructions about their limits. | Retrieved passages source labels aur un ki hudood ki hidayat ke saath Judge ya Counsel ke prompt mein shamil hotay hain. |
| Hallucination prevention | RAG can give the model useful references and remind it not to invent facts, but it cannot guarantee that every generated claim is correct. | RAG model ko references aur facts na bananay ki hidayat deta hai, lekin har jawab ke sahi honay ki guarantee nahi deta. |
| RAG versus fine-tuning | RAG supplies references at question time and can update them by changing the index. Fine-tuning changes model weights through training data. | RAG sawal ke waqt references deta hai aur index update karke badla ja sakta hai. Fine-tuning training data se model ke weights badalti hai. |

