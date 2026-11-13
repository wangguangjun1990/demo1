## Why

The travel agent already demonstrates streamed model and tool orchestration, but it forgets user preferences between conversations and cannot ground destination guidance in an inspectable knowledge source. Adding explicit, user-controlled memory and local retrieval makes the demo teach two important agent patterns without introducing accounts, uploads, or external crawling.

## What Changes

- Add an anonymous local profile identifier and SQLite-backed travel preferences that survive new conversations and backend restarts.
- Let the agent propose fixed-category preference memories while requiring explicit user confirmation before persistence.
- Add a local `search_travel_knowledge` tool over bundled, source-labelled Markdown documents using Chinese tokenization and BM25 ranking.
- Stream applied memories, pending memory suggestions, and knowledge citations as typed application events.
- Add preference and citation panels where users can confirm, ignore, delete, or clear memories and inspect answer sources.
- Preserve the current in-memory conversation lifecycle, weather tool, Amap MCP boundary, demo mode, and backwards-compatible conversation creation.

## Capabilities

### New Capabilities

- `travel-preference-memory`: Anonymous profile creation, fixed-category preference persistence, user-confirmed memory suggestions, memory application, and deletion.
- `travel-knowledge-retrieval`: Startup-validated bundled knowledge documents, Chinese BM25 retrieval, model-visible knowledge tool behavior, and source citations.
- `memory-citation-ui`: Versioned SSE events and frontend controls for applied memories, pending suggestions, saved preferences, and knowledge citations.

### Modified Capabilities

None.

## Impact

- Extends the FastAPI conversation and profile APIs and the versioned SSE event union.
- Extends the agent runtime context, local tool inventory, trip-planner skill, and readiness checks.
- Adds a local SQLite runtime database plus `jieba` and `rank-bm25` backend dependencies.
- Extends React state, API helpers, sidebar UI, and deterministic demo behavior.
- Adds bundled Markdown knowledge documents and backend, frontend, and end-to-end coverage.
