# Architecture

## Runtime Flow

```text
React
  | Bearer principal (production), POST message, receive application SSE
  v
FastAPI conversation and stream boundary
  |-- SQLite conversations / messages / run diagnostics
  |
  v
LangGraph travel agent: gpt-5.6-sol / high
  |-- model node -- conditional edge -- tool node -- model node
  |
  v
ToolRouter
  +-- local query_weather --> random simulation (default) or Open-Meteo
  +-- local search_travel_knowledge --> bundled Markdown / jieba / BM25
  +-- local propose_travel_preference --> pending suggestion only
  +-- local submit_itinerary --> strict Pydantic validation
  +-- allowlisted maps_* --> Amap MCP Streamable HTTP
```

The backend translates every provider event into a versioned application event. The browser sees safe reasoning summaries, tool duration, sanitized result details, and final facts, not provider payloads, prompts, chain-of-thought, keys, or credential-bearing URLs. Production resource access is scoped to the authenticated principal subject.

In non-demo mode, LangGraph owns the model/tool control flow while the application retains its `TravelAgent.stream` and `AgentSignal` boundaries. The graph has explicit model and tool nodes with a conditional completion edge. `AGENT_ORCHESTRATOR=legacy` selects the compatibility loop during migration; both orchestrators share the same execution steps, so fallback does not fork tool or safety behavior. Conversation persistence remains application-owned and is not duplicated in a LangGraph checkpointer at this stage.

## Tool Inventory

The local model-visible tools are:

- `query_weather`, the sole weather authority.
- `search_travel_knowledge`, an offline search over startup-validated educational Markdown.
- `propose_travel_preference`, which emits a pending suggestion and never persists by itself.
- `submit_itinerary`, which accepts only the application-owned itinerary schema and has no external side effect.

The reviewed Amap allowlist is:

- `maps_geo`
- `maps_text_search`
- `maps_search_detail`
- `maps_distance`
- `maps_direction_walking`
- `maps_direction_driving`
- `maps_direction_transit_integrated`

Discovery is fail-closed. `maps_weather`, unknown tools, missing required tools, and incompatible schemas are not accepted. A live smoke test must confirm the inventory with the deployment credential before production use.

## Skill Boundary

The trip-planner skill is a Markdown policy loaded at startup. It defines clarification, source ownership, tool order, factuality, failure behavior, and structured output. It is not executable and does not bypass ToolRouter validation.

## Preference Memory

The browser stores an anonymous UUID and supplies it when creating later conversations. FastAPI binds the effective profile ID to the in-memory conversation, so a message stream cannot switch profiles. Confirmed preferences use six fixed categories and are persisted in a local SQLite database; complete chat history remains in memory.

At the start of a turn, confirmed preferences are read into a backend-authored context block and streamed as `memory_context`. The agent may call `propose_travel_preference`, but this produces only `memory_suggestion`. A separate user action calls the preference API before anything is saved. Single-item and clear-all deletion are supported.

The UUID is correlation data, not authentication. Anonymous access is limited to demo mode's local single-user environment.

In production mode, the API requires a signed bearer token and binds profiles, conversations, and runs to its stable `sub`. Demo mode uses the explicit `local-demo` principal. The bundled HMAC verifier is a replaceable reference boundary for OIDC or a trusted identity gateway.

## Durable Runtime State

SQLite stores profiles, conversations, ordered messages, agent runs, and tool-call diagnostics with foreign keys, WAL mode, and bounded history. Successful run completion and its assistant message are committed in one transaction. Failed and cancelled runs receive terminal status without a completed assistant message. Startup uses idempotent schema creation, so existing preference data is unaffected.

## Knowledge Retrieval

Bundled Markdown documents contain a stable ID, title, city, topics, official source URL, update date, educational marker, and content. Startup validates the corpus, tokenizes Chinese text with `jieba`, and builds an in-memory BM25 index. Invalid or duplicate documents make the knowledge readiness check fail closed.

`search_travel_knowledge` returns at most the configured top K positive matches. The agent assigns turn-local identifiers such as `K1`, includes those markers in knowledge-derived answer text, and emits one deduplicated `citations` event with source metadata before `message_end`. Full document bodies and filesystem paths are not sent to the browser.

## Streaming

React uses `fetch` because the request is POST with JSON and the response is `text/event-stream`. `AbortController` cancels the HTTP request. FastAPI observes disconnection and cancels the active async generator, model request, weather HTTP call, or MCP call.

SSE envelopes include a unique event ID and monotonic sequence. The client ignores duplicate or stale events. Reverse proxies must disable response buffering; see `deploy/nginx.conf.example`.

`reasoning_summary` events describe safe execution stages such as request analysis, tool selection, and result integration. They are application-generated progress summaries rather than raw model reasoning. Each `tool_start` and `tool_result` pair shares a unique activity ID so repeated calls to the same tool remain independently observable.

`memory_context`, `memory_suggestion`, and `citations` extend the same version-1 envelope. Preference categories use the public field `preference_key` so the general secret-redaction rule for fields named `key` remains fail-closed.

The first `message_start` and terminal `message_end` include the stable run ID. The owner-scoped run diagnostics endpoint exposes only timings, statuses, iteration counts, token usage, safe error classes, and tool attempt counts.

## Tool Resilience

`ToolRouter` applies per-tool semaphores, a total attempt timeout, and bounded retries. Only transient weather and Amap provider failures are retryable; validation, unregistered tools, internal errors, and cancellation fail immediately. Provider exceptions are converted to stable safe error classes before reaching the model, stream, logs, or diagnostics.

## Evaluation Gate

The fixture-driven offline evaluator runs deterministic demo scenarios for clarification, trusted weather selection, route planning, structured itinerary output, pending memory, citations, prompt-injection resistance, and confirmed memory. Provider failure and cancellation propagation are covered in the same evaluation test module. `scripts/verify.ps1` runs the evaluator before the broader test suite.

## Readiness

Demo mode validates the skill, SQLite schema, knowledge corpus, and deterministic adapters. Real mode additionally requires both credentials, retrieves the exact OpenAI model, discovers Amap MCP tools, and validates the allowlist. No automatic model fallback exists.

## Test Strategy

- Python unit and contract tests cover state isolation, weather normalization, validation, redaction, allowlisting, and stream contracts.
- Python tests additionally cover SQLite persistence, profile isolation, preference confirmation, corpus validation, BM25 ranking, citation ordering, and sanitized payloads.
- React tests cover streaming reducer behavior, tool state, preference controls, and citation rendering.
- Playwright covers existing flows plus profile reuse, memory confirmation/application/clearing, and knowledge citations against the deterministic backend.
- Live smoke tests are opt-in and credential-gated.

