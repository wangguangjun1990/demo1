## Context

The application currently creates expiring in-memory conversations and passes only message history to one travel agent. The browser has no stable local identity, the local tool inventory contains weather only, and itinerary answers cannot cite a maintained travel knowledge source. The change must remain a local learning demo, work deterministically in demo mode, preserve the existing weather and Amap trust boundaries, and avoid turning an anonymous UUID into an authentication claim.

## Goals / Non-Goals

**Goals:**

- Persist a small, validated set of travel preferences across conversations and backend restarts.
- Make every memory write explicit and reversible while showing which saved preferences affected a turn.
- Demonstrate retrieval-augmented generation with a model-visible local knowledge tool and inspectable citations.
- Extend the versioned SSE application contract without exposing prompts, raw provider payloads, database paths, or credentials.
- Keep existing clients that create a conversation without a request body working.

**Non-Goals:**

- Authentication, authorization, cloud sync, shared profiles, or horizontal database coordination.
- Full chat-history persistence, embeddings, a vector database, document upload, or web crawling.
- Treating bundled knowledge as live operational truth for prices, opening hours, alerts, or emergencies.
- Automatically saving a preference inferred by the model.

## Decisions

### Use a browser-owned anonymous profile ID with server validation

`POST /api/conversations` accepts an optional `profile_id` and returns both the conversation and effective profile IDs. The browser stores the returned UUID in `localStorage` and reuses it for later conversations. Missing or invalid IDs are replaced with a generated UUID. Conversations retain the effective profile ID so stream requests cannot switch profiles mid-conversation.

This preserves the current no-login experience and keeps the profile boundary explicit. Cookies were rejected because they obscure the teaching contract and complicate CORS; treating the UUID as authorization was rejected because it provides no identity proof.

### Store only fixed-category preferences in SQLite

The backend uses the Python standard-library SQLite driver behind an asynchronous repository facade guarded by an `asyncio.Lock`. The table stores profile ID, preference key, normalized JSON value, creation time, and update time with a unique profile/key constraint. Allowed keys are `travel_pace`, `budget_level`, `transport_modes`, `interests`, `dietary_preferences`, and `accessibility_needs`; values have bounded lengths and list sizes.

SQLite is sufficient for a local single-process demo and demonstrates durable memory without deploying another service. Full conversations remain in memory. The database uses WAL mode and is created in the configured runtime data directory, which is excluded from source control.

### Separate memory suggestion from persistence

The local model-visible `propose_travel_preference` tool validates a fixed key and value and returns a display-safe suggestion. Agent execution emits a `memory_suggestion` event but does not write the repository. The frontend persists a suggestion only after the user selects Save through the profile preference API; Ignore is client-local and has no backend side effect.

At turn start, the backend reads saved preferences for the conversation profile, emits `memory_context` when entries exist, and passes them as a delimited, backend-authored context block to the agent. Saved preferences are never inserted as user messages.

### Use bundled Markdown plus Chinese BM25 retrieval

Knowledge documents live under a configured directory and contain a small YAML-like metadata header with stable ID, title, city, topics, source URL, and updated date followed by Markdown content. Startup validates uniqueness, URLs, dates, non-empty content, and size limits. `jieba` tokenizes Chinese content and `rank-bm25` ranks documents in memory; `search_travel_knowledge` returns at most the configured top K positive matches.

BM25 was selected over embeddings because it is deterministic, offline, inspectable, and works in demo mode. The tool returns stable citation IDs, excerpts, source URLs, and update dates. Empty queries and no-match searches return typed, non-fabricated outcomes.

### Stream memory and citation data as application events

The event union adds `memory_context`, `memory_suggestion`, and `citations`. The agent collects successful knowledge hits used during a turn and emits one deduplicated `citations` event before completion. Knowledge results use `[K1]`, `[K2]`, and so on; the skill requires those markers for knowledge-derived claims. The browser stores applied memories, pending suggestions, and citations separately from chat text and renders them in the context sidebar.

The existing `tool_start` and `tool_result` events remain the observable execution trace for both new local tools. Raw document bodies and database records are not streamed.

### Keep demo and real execution behavior aligned

The real agent decides when to call knowledge search or propose a preference under the trip-planner skill. The deterministic demo agent recognizes explicit preference phrases and knowledge-oriented travel questions, invokes the same router tools, and emits the same events. Both modes share validation, repositories, tool result summaries, and frontend contracts.

## Risks / Trade-offs

- [Anonymous profile IDs are not access control] -> Document the local-demo boundary, use unguessable UUIDs, and never claim the endpoints are authenticated.
- [Model suggests an incorrect or sensitive preference] -> Restrict categories and values, require explicit confirmation, and support single-item and clear-all deletion.
- [Bundled travel information becomes stale] -> Require source URL and update date, show them with every citation, and label the corpus as educational material.
- [Chinese lexical search misses paraphrases] -> Use `jieba`, topic/city metadata, and deterministic BM25; leave semantic embeddings out of this lightweight version.
- [SQLite operations block the event loop] -> Keep records small, serialize short operations, and move database calls through `asyncio.to_thread`.
- [New event types break older reducers] -> Preserve event version `1`; unknown events are already ignored and existing event shapes remain unchanged.

## Migration Plan

1. Add configuration defaults, dependencies, runtime data ignore rules, and bundled knowledge documents.
2. Add preference and knowledge repositories and validate both during service startup.
3. Extend agent context, tools, skill rules, and SSE event models.
4. Add profile APIs and update the browser profile lifecycle and sidebar.
5. Run backend, frontend, Playwright, lint, type-check, and build verification.

The SQLite schema is created idempotently and contains only new data, so no existing data migration is required. Rollback stops using the new APIs and tools; deleting the runtime database removes only saved demo preferences.

## Open Questions

None.
