# Courtly Phase 3A Retrieval Benchmark Results

Date: 2026-12-16  
Status: **NOT RUN — genuine E5 retrieval benchmark blocked by missing local model and sandbox network permissions.**

## What is established

- Local Ollama reports the `qwen2.5:3b` model as available.
- The E5 ONNX model snapshot is not present in the active checkout or checked user model cache.
- The current backend environment lacked NumPy, ONNX Runtime, Tokenizers, and Hugging Face Hub. Pinned wheels were installed into a temporary package directory for the attempt; the shared environment was not changed.
- The pinned model download attempt failed with `WinError 10013`, which denied socket access to Hugging Face.
- The persistent RAG index was read-only inspected and contains zero documents/chunks.

Therefore no semantic retrieval scores, paired Ollama answers, or improvement result are reported. Hash/mock embeddings were not substituted for the real benchmark.

## Reproducible paired benchmark added

`backend/scripts/benchmark_rag_ollama.py` defines six queries against the twelve synthetic notes. It builds an isolated SQLite index with the pinned `intfloat/multilingual-e5-small` local ONNX model, records expected-document Recall@3 and mean reciprocal rank, and requests a base answer and a RAG-context answer from the same loopback Ollama model with identical prompts except for the labeled retrieved reference section. It saves raw pairs and source references in JSON and CSV.

The script refuses mock LLM mode, mock embeddings, and non-loopback inference endpoints. It does not score legal accuracy or claim that RAG improves law-related correctness. Human review is required for a qualitative comparison.

## Run when model assets are available

From `backend/`, with the backend requirements installed, local E5 files downloaded, Ollama running with `qwen2.5:3b`, and `LLM_PROVIDER=ollama` plus a loopback `LLM_BASE_URL` configured:

```powershell
$python = "..\..\courtly-main\backend\.venv\Scripts\python.exe"
& $python -m scripts.benchmark_rag_ollama --embedding-model-path .\models\multilingual-e5-small --llm-model qwen2.5:3b --output-dir ..\data\benchmarks\phase3a_rag
```

The benchmark's isolated working index is created in a unique temporary directory. It does not ingest into `courtly_rag.db` or alter student data.

## Phase 3A.1 retrieval and paired benchmark status (2026-12-16)

No genuine semantic query was run because there is no real E5 embedding model and the persistent index contains zero documents and chunks. No score, passage, source reference, similarity value, or retrieval latency is available.

Required query coverage remains NOT RUN: contract breach; delayed delivery; defective goods; contractual compensation; causation; mitigation; commercial evidence; irrelevant/out-of-scope. Synthetic-only test fixtures are not reported as a legal retrieval benchmark.

Ollama /api/tags previously showed qwen2.5:3b available, but no inference was invoked in this Phase 3A.1 attempt. The with-RAG/without-RAG paired run is NOT RUN: there is no authentic corpus/index to compare. No accuracy or improvement claim is made.


## Phase 3A.2 verified synthetic retrieval and paired Ollama run (2026-12-16)

**Correction to Phase 3A.1:** real E5 model assets were present; prior missing-file status was incorrect. Real E5 inference and semantic search were run as described here. This benchmark covers only synthetic educational notes; it is not Pakistani-law retrieval or a legal-accuracy evaluation.

### Retrieval smoke queries

The isolated index contained 12 synthetic notes / 90 chunks and real 384-dimensional E5 vectors. Representative actual retrievals were:

| Query topic | Retrieved synthetic source / section | Similarity | Latency |
| --- | --- | ---: | ---: |
| Delayed delivery | Educational Note: Contractual Obligations, §4; next: Freight obligations | 0.8192 | 51.47 ms |
| Defective goods | Educational Note: Notice Requirements, §2; next: Mitigation | 0.8102 | 31.23 ms |
| Compensation and causal link | Educational Note: Material Breach, §2; next: Contractual Damages, §5 | 0.8301 | 29.84 ms |
| Mitigation | Educational Note: Mitigation of Damages heading; next §5 | 0.8578 | 31.54 ms |
| Seller/buyer obligations | Educational Note: Contractual Obligations heading; next Consideration, §3 | 0.7896 | 35.53 ms |

These section labels belong to teaching notes, not statutory Acts. They must not be cited as Pakistani-law provisions.

### Paired generation benchmark

The existing `scripts/benchmark_rag_ollama.py` ran successfully with local Ollama `qwen2.5:3b` on six synthetic educational questions, generating six no-RAG and six with-RAG responses. Both arms used the same system/user question, except the RAG arm received a clearly labelled untrusted synthetic reference section. Settings: temperature 0, maximum 300 tokens, 90-second timeout, no retries. Real local E5 retrieval: expected-document Recall@3 **1.000** and mean reciprocal rank **1.000** over six queries. These are retrieval-target metrics, not answer quality scores. The report marks legal accuracy unscored and human review false.

Raw response artifacts (copied byte-for-byte from the isolated run) are in:
- `data/benchmarks/phase3a2_synthetic_rag_20261216/courtly_phase3a_rag_benchmark.json`
- `data/benchmarks/phase3a2_synthetic_rag_20261216/courtly_phase3a_rag_benchmark.csv`

The raw answers illustrate why this is not law validation: the base formation answer mentions the UCC/common law, and one RAG answer introduces hypothetical contract terms (14-day delivery and moisture conditions) not supplied by the question. No score or finding that RAG improves legal correctness is claimed.

**Limit:** contract breach, late delivery, defective goods, compensation, seller/buyer duties, causation and mitigation were explored only through synthetic notes. The actual statute PDFs were not indexed, so no Pakistani legal section passage, section-verification result, or statute retrieval latency exists. The benchmark does not cover Judge/Counsel/Evaluator role grounding or Witness isolation.

## Phase 3A.4 persistent-index retrieval check (2026-12-17)

Queries below used the real multilingual E5 local provider against `backend/courtly_rag.db` (top 3, threshold 0.30). They demonstrate retrieval only, not legal correctness.

| Query | Top returned source and reference | Score | Interpretation |
| --- | --- | ---: | --- |
| Contract breach / obligations | Synthetic note `05_breach_of_contract`, “What is Breach?” | 0.8729 | Educational note, not statute. |
| Delayed delivery | Synthetic note `04_contractual_obligations`, “Obligations in a Supply Contract” | 0.7969 | No Pakistani authority available. |
| Defective goods / quality testing | Synthetic note `08_causation_and_loss`, “Loss Must Be Established” | 0.8091 | Related but not a direct goods-law answer; relevance limitation. |
| Compensation / causation | Synthetic note `08_causation_and_loss`, “The Causation Requirement” | 0.8638 | Not a Pakistani legal section. |
| Seller/buyer obligations | Synthetic note `03_consideration`, “Commercial Context” | 0.8253 | Weak specificity for Sale of Goods law. |
| Partnership disputes | Synthetic notes ranked first; JSSR article appears third, source PDF p.2 / printed p.423 | 0.7626 (article) | Comparative article is not Pakistani authority. |
| Corporate law / international business | JSSR article, source PDF p.3 / printed p.424 | 0.8751 | Foreign/comparative secondary source. |
| Pakistan-only breach filter | No results | n/a | Correctly excludes foreign article and synthetic material from Pakistani authority results. |

Warm query latency was about 44-51 ms; the first query took about 4.46 s while the local model initialized. The results expose a corpus coverage problem: Pakistani statutes remain absent, and synthetic notes are not a substitute. Similarity scores are not confidence in legal truth. The JSSR article is licensed CC BY-NC 4.0 for attributed noncommercial reuse; its local file chain remains unverified.
