"""
Courtly Legal RAG Engine — Phase 8
====================================
Modular retrieval-augmented generation system for Courtly's AI courtroom.

Sub-modules:
  config      — RAG configuration, environment variables, feature flag
  models      — Pydantic schemas for chunks, results, ingestion reports
  embeddings  — Embedding provider abstraction + OpenAI + mock implementations
  store       — SQLite vector store (pure Python cosine similarity, zero extra deps)
  chunker     — Text cleaning and semantic chunking with metadata preservation
  ingestor    — Document ingestion pipeline with deduplication and reporting
  retrieval   — Legal retrieval service with metadata filtering and ranking
  context     — Source-aware context builder for LLM prompt injection
  security    — Prompt-injection defence helpers
"""
