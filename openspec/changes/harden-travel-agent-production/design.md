## Context

The application is a single-process learning demo. Conversations are held in memory, profile UUIDs are bearer-like correlation values, itinerary data is parsed from markdown, tool failures have limited classification, and logs do not provide per-run quality or cost signals. The existing strengths are a typed SSE boundary, explicit preference confirmation, fail-closed tool discovery, secret redaction, and deterministic demo adapters; the design preserves those boundaries.

## Goals / Non-Goals

**Goals:**

- Establish deterministic regression evidence before changing orchestration behavior.
- Make itinerary delivery schema-valid, conversations restart-safe, and production access owner-scoped.
- Make read-only tool execution bounded and diagnosable without exposing sensitive provider data.
- Keep demo mode easy to run and backward compatible.

**Non-Goals:**

- Booking, payment, order mutation, background jobs, multi-agent delegation, vector retrieval, or automatic model routing.
- Storing raw chain-of-thought, complete prompts, credentials, or provider payloads.
- Replacing SQLite with a distributed database in this iteration.

## Decisions

1. **Evaluation precedes behavior changes.** A fixture-driven pytest suite will execute deterministic demo and fake-model scenarios and emit machine-readable aggregate results. This is cheaper and more reproducible than using live model calls as the default gate; live smoke remains opt-in.

2. **The application owns the itinerary schema.** `TripItinerary` and child Pydantic models are the canonical contract. The real agent asks the Responses API for a strict structured final object, while a compatibility parser remains only for demo/legacy text during migration. Invalid output produces text without an itinerary event rather than accepting malformed data.

3. **One SQLite runtime repository owns conversations and diagnostics.** Messages, agent runs, and tool calls use foreign keys and WAL mode. Repository methods remain asynchronous through `aiosqlite`. SQLite is appropriate for the local/single-node target; the repository interface keeps a future PostgreSQL migration possible.

4. **Authentication is explicit and mode-aware.** Demo mode creates an anonymous local principal. Production mode requires a signed bearer token with a stable subject. Profile IDs remain public identifiers but every profile and conversation is bound to a subject and all access checks fail closed. A configurable HMAC token format avoids adding an identity provider to this demo while defining a replaceable principal dependency.

5. **Tool execution policy stays in `ToolRouter`.** Per-tool semaphores, overall timeouts, retry classification, jitter-free deterministic backoff, and normalized errors wrap all model-visible tools. Only read-only allowlisted tools are retryable. Cancellation is never converted into a retry.

6. **Operational data is structured and privacy-safe.** Agent and tool runs persist timestamps, status, model, iterations, tool name, latency, error class, and token counts when supplied by the provider. Message bodies remain in the conversation store, but diagnostics never duplicate prompts or raw tool arguments/results.

7. **Deployment is additive.** Existing preference data is retained. New tables use idempotent creation; demo conversations may remain anonymous. Production startup fails when authentication configuration is absent.

## Risks / Trade-offs

- [SQLite writer contention under high concurrency] -> Keep transactions short, enable WAL/busy timeout, expose failures in readiness, and document the single-node limit.
- [Strict output reduces natural response flexibility] -> Separate user-facing text from the itinerary object and treat the object as optional for non-planning turns.
- [Retrying providers increases tail latency] -> Retry only classified transient failures with a small configured bound and include attempt counts in diagnostics.
- [Local HMAC authentication is not enterprise SSO] -> Isolate it behind a principal resolver and document replacement with a trusted gateway/OIDC verifier.
- [Evaluation fixtures can overfit deterministic behavior] -> Measure contract-level outcomes and retain an opt-in live smoke suite.

## Migration Plan

1. Add evaluation fixtures and run them against the unchanged implementation.
2. Add itinerary models and compatibility handling, then switch real-model structured output.
3. Initialize runtime tables and migrate conversation operations behind the repository interface.
4. Add principal resolution in permissive demo mode, then require it when `DEMO_MODE=false`.
5. Enable tool execution policy and diagnostics with conservative defaults.
6. Update readiness, documentation, and verification. Rollback disables production auth/tool policy settings and uses the prior application version; additive SQLite tables can remain.

## Open Questions

- The eventual enterprise identity provider and token verification mechanism are deployment-specific; the local signed-token resolver is the reference boundary, not the final SSO choice.
- PostgreSQL becomes necessary when the service is deployed across multiple writable nodes.
