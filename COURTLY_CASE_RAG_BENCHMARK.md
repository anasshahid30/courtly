# Courtly Case RAG Benchmark

**Run date:** 27 December 2026  
**Embedding provider:** local ONNX `intfloat/multilingual-e5-small`, 384 dimensions  
**Search:** default retrieval thresholds, `top_k=5`, jurisdiction `Pakistan`, exact case ID and version filters, student role, duplicate-document collapse

## Corpus state

The indexer added 107 student-visible documents and 310 chunks to the pre-existing store. Final totals: **120 documents / 480 chunks**. The RAG database backup created before indexing is `backend/courtly_rag.backup-20261227T071155547111Z.db`.

## Results

The benchmark used 12 issue-focused queries, three per case, with 35 manually specified expected source documents in total.

| Metric | Result |
|---|---:|
| RAG available | 12/12 queries |
| At least one result in top five | 12/12 (100%) |
| Expected-source recall@5 | 21/35 (60.0%) |
| Expected-source precision@5 | 21/60 (35.0%) |
| Cross-case-specific document leaks | 0 |

Expected source matches per query:

| Level | Query 1 | Query 2 | Query 3 | Total |
|---|---:|---:|---:|---:|
| 2 | 2/3 | 1/3 | 2/3 | 5/9 |
| 3 | 2/3 | 1/3 | 1/3 | 4/9 |
| 4 | 2/3 | 3/3 | 2/3 | 7/9 |
| 5 | 1/2 | 2/2 | 2/4 | 5/8 |

## Interpretation and limits

Every query returned a result and case-specific filters prevented cross-case document retrieval in this sample. Expected-source recall is **60%**, so the benchmark does not establish that the index reliably retrieves every key exhibit. Precision uses a curated expected-source set rather than an exhaustive relevance judgment; the 35% value is diagnostic and should not be read as a general-quality score.

This was a CPU/local embedding retrieval benchmark, not an end-to-end generative answer evaluation. It does not test legal correctness, source authentication, model grounding, or the quality of a student-facing answer. Repeat with a reviewed query set, graded relevance pool, and a stable deployed evaluator before using the metrics for release acceptance.
