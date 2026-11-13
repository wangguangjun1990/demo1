## Context

The repository currently contains OpenSpec configuration but no application code. The change creates a learning-oriented full-stack travel assistant that makes the boundaries between model reasoning, a local tool, a skill, and an MCP service visible and testable.

The browser must support streamed chat, while all credentials and tool execution remain in a Python backend. Weather is intentionally implemented as a local tool. Place and route facts come from the official Amap MCP Server. Although Amap MCP also offers weather, exposing that capability would defeat the learning boundary and make tool selection nondeterministic.

The requested model is `gpt-5.6-sol` with `high` reasoning effort. The local Codex model catalog currently marks that model as API-supported, but runtime entitlement still depends on the configured OpenAI account and must be verified rather than assumed.

## Goals / Non-Goals

**Goals:**

- Demonstrate one Python agent coordinating a local weather tool, a Markdown skill, and allowlisted MCP tools.
- Provide a responsive React chat experience that streams answer text and safe execution-status events.
- Keep weather, place, distance, and route facts traceable to external tool results.
- Keep model, weather-provider, and Amap credentials exclusively in the backend.
- Make weather-only, route-only, and combined itinerary flows independently testable.
- Fail clearly on missing configuration, unavailable model access, MCP schema drift, provider failures, and client cancellation.

**Non-Goals:**

- Multi-agent delegation, autonomous background trips, voice interaction, bookings, payments, or live navigation.
- Long-term user memory, authentication, shared conversations, database persistence, or horizontal scaling in the first version.
- A native embedded map. The UI may render structured route details and an external Amap link when the MCP result provides one.
- Exposing model chain-of-thought or forwarding raw provider events to the browser.
- Production guarantees for traffic, weather alerts, or emergency guidance.

## Decisions

### Use a React SPA and a FastAPI orchestration boundary

The frontend will use React with TypeScript and a lightweight build tool. FastAPI will expose conversation and health endpoints and will own model calls, tool execution, MCP sessions, skill loading, normalization, and logging.

This boundary prevents browser access to secrets and gives the backend one place to enforce tool policy. A server-rendered UI was considered but would obscure the client-side streaming and state-management lessons central to this demo.

### Stream versioned application events over HTTP

Each user turn will use `POST /api/conversations/{conversation_id}/messages/stream` and return `text/event-stream`. React will consume the response with `fetch` so the request can carry a JSON body and the response can be cancelled with `AbortController`.

The backend will translate provider-specific events into a versioned application envelope. Initial event types are `message_start`, `tool_start`, `tool_result`, `text_delta`, `itinerary`, `message_end`, and `error`. Events will carry identifiers and sequence numbers so the UI can reject duplicates and preserve order. Tool events contain display-safe summaries, never prompts, chain-of-thought, credentials, raw MCP connection URLs, or unrestricted provider payloads.

WebSocket was considered but rejected for the first version because a chat turn is a request followed by a unidirectional stream. The transport can be revisited if voice or concurrent bidirectional control is added.

### Keep one backend-controlled agent loop

The backend will call the OpenAI Responses API with model `gpt-5.6-sol`, reasoning effort `high`, and a tool set assembled by a `ToolRouter`. The router exposes exactly one local weather tool plus the approved Amap MCP tools. Model tool requests are validated, dispatched, normalized, returned to the model, and repeated until a final response or configured loop limit is reached.

The backend will perform a model-access probe during startup/readiness. When access is absent, readiness and chat calls will return a stable configuration error rather than silently selecting a different model. Spawning `codex exec` was rejected because Codex CLI brings unrelated coding tools, user-session coupling, and unsuitable concurrency and security boundaries for a web service.

### Load the trip-planning skill as versioned instructions

`skills/trip-planner/SKILL.md` will be loaded and validated at startup, then composed with a small base system instruction for travel conversations. It defines when to clarify ambiguous requests, which source owns each fact, how tools are sequenced, and the required itinerary shape.

The skill is instructions and policy, not an executable tool. Keeping it separate from Python code makes its behavioral effect inspectable and allows tests to assert required rules are present. Missing or malformed skill content makes the backend not ready.

### Make the local weather tool the sole weather authority

The model-visible contract accepts a city or district and an ISO date and returns normalized conditions, minimum and maximum temperature, precipitation probability, wind, source, and observation time. A provider adapter hides provider-specific geocoding and response formats. The first implementation may use Open-Meteo to reduce setup friction, while preserving an interface that permits another provider later.

The weather tool validates dates and provider responses and returns typed failures. The agent must disclose unavailable weather instead of inventing it.

### Connect to Amap through a fail-closed MCP adapter

The backend will use the Python MCP SDK and the official Streamable HTTP endpoint. At startup it discovers server tools, compares them with a configured exact-name allowlist, and exposes only the required place search, geocoding, distance, and walking, driving, or transit route capabilities.

Any Amap weather tool and every unknown newly discovered tool remain unavailable to the model. Missing required tools make readiness fail with a sanitized schema-mismatch error. This exact-name allowlist is preferred over filtering descriptions because tool descriptions can change and may be localized.

MCP results will be validated and normalized before entering model context. Timeouts, upstream errors, malformed results, and ambiguous places become typed outcomes the agent can explain or use to request clarification.

### Keep initial conversation state in process behind an interface

The first version will store conversation messages and safe execution metadata in an in-memory repository with bounded history and expiry. This keeps the demo runnable without infrastructure while leaving a repository interface for future Redis or database storage. Restart persistence and multi-instance consistency are explicitly out of scope.

### Test boundaries with fakes and a small optional live suite

Unit tests will cover event serialization, skill loading, tool validation, allowlisting, cancellation, and tool-loop limits. Contract tests will use fake OpenAI, weather, and MCP adapters to prove which source is called for each scenario. React tests will validate incremental rendering and state transitions. End-to-end tests will exercise the browser against deterministic backend fakes. Live provider smoke tests will be opt-in and credential-gated.

## Risks / Trade-offs

- [Model access differs by account] -> Probe configured model access during readiness, never auto-fallback, and return a clear operator-facing error.
- [High reasoning increases latency and cost] -> Keep it as an explicit configuration, record latency and tool counts, and avoid unnecessary model turns.
- [MCP tool names or schemas change] -> Discover at startup, compare to an exact allowlist, validate schemas, and fail closed.
- [Amap exposes an unwanted weather tool] -> Never register it; verify the model-visible tool inventory in automated tests.
- [SSE can be buffered by reverse proxies] -> Set no-cache and no-buffer headers, emit heartbeats, and document proxy configuration.
- [Client cancellation leaves upstream work running] -> Propagate disconnect cancellation to the model request, local HTTP call, and MCP task.
- [Model fabricates operational details] -> Require tool evidence for weather and route facts, preserve provenance internally, and test answers against supplied tool results.
- [In-memory conversations are lost on restart] -> Treat persistence as a non-goal and isolate storage behind a repository interface.
- [External providers are unavailable] -> Apply strict timeouts, typed failures, safe retries only where idempotent, and honest partial responses.

## Migration Plan

1. Scaffold the independent frontend and backend applications with health checks and configuration validation.
2. Implement and contract-test SSE before connecting external services.
3. Add the weather adapter and local tool with deterministic tests.
4. Add the Amap MCP adapter, exact allowlist, and fake-server contract tests.
5. Add the model loop and skill, then connect tool events to the stream.
6. Add structured itinerary rendering and end-to-end scenarios.
7. Run optional live smoke tests with separately supplied credentials.

Rollback consists of stopping the two applications and removing their deployment configuration; this is a greenfield change with no existing data or API consumers to migrate.

## Open Questions

- Confirm the weather provider for the first implementation; Open-Meteo is the default design assumption.
- Resolve the exact Amap MCP tool names from live discovery when credentials are available, then commit that reviewed allowlist before enabling live traffic.
- Confirm the target OpenAI account can call `gpt-5.6-sol` before implementation is considered deployable.
