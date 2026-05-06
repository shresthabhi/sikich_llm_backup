# Sikich Assistant — Knowledge Transfer

This folder is the audience-facing reference for the Sikich Assistant Knowledge Transfer program. Each session has a standalone document you can keep after the live walkthrough.

## Sessions

| # | Session | Focus | Duration |
|---|---------|-------|----------|
| 1 | [Foundation: System, Stack, First Flow](./session_1_foundation.md) | Architecture overview, Azure stack, repo layout, orchestrator + repository patterns, local dev setup, glue conventions | 60 min |
| 2 | [Ingestion & Retrieval Pipeline](./session_2_ingestion_retrieval.md) | Upload pipeline, SmartChunker, metadata model, AdvancedRetriever, SSE streaming, enrichment hooks, reprocessing | 60 min |
| 3 | Agent, Knowledge Graph & Generation *(forthcoming)* | RAGAgent + LangGraph, 14 tools, document generation (DOCX), presentation generation (PPTX), Cosmos Gremlin graph | 60 min |
| 4 | Edge Cases, Ops & Extensibility *(forthcoming)* | Anonymization, reprocessing, frontend state, deployment, "adding new things" recipes, roadmap | 60 min |

## How these docs relate to `docs/image_documentation/`

The KT docs in this folder are **session-shaped narratives** — built to be read after a 60-minute walkthrough, with design decisions and the "why" called out. They are **not** a replacement for the deeper reference at [`docs/image_documentation/`](../image_documentation/), which contains 60+ module-level deep-dives, sequence diagrams, and dependency graphs.

When the KT doc says *"deeper detail at [link]"*, follow the link. The two are complementary:

- **`docs/KT/`** answers "what do I need to know to start working on this?"
- **`docs/image_documentation/`** answers "how exactly does X module work?"

## Other handover artifacts

- [`CLAUDE.md`](../../CLAUDE.md) — top-level project guide (note: lags real code in places; KT docs and `docs/image_documentation/` are more current)
- [`abhinav-docs/plans/`](../../abhinav-docs/plans/) — forward-looking plans (auth, chat history, concurrency, tag-based search, Foundry migration)
