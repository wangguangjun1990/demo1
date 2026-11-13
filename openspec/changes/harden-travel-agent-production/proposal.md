## Why

The travel agent already demonstrates model orchestration, safe tool routing, streaming, memory, and citations, but its correctness is not measured against a repeatable scenario set and its runtime state is not safe for restart, multi-instance, or multi-user deployment. This change establishes a regression baseline first, then hardens the smallest production-critical boundaries in dependency order.

## What Changes

- Add a deterministic agent evaluation suite covering tool selection, grounded answers, clarification, memory, citations, failure handling, and adversarial inputs.
- Replace markdown-fence itinerary extraction with a strict application-owned itinerary schema while retaining the existing SSE itinerary event.
- Persist conversations, messages, and agent/tool runs in SQLite so restart and multiple application workers do not silently lose history.
- Require an authenticated principal in production mode and scope profile and conversation access to that principal; demo mode remains explicitly anonymous.
- Add bounded retries for retryable read-only provider failures, per-tool concurrency limits, stable timeout/error classification, and run cancellation propagation.
- Record privacy-safe run and tool metrics for latency, outcome, iteration count, and estimated model usage without storing prompts, secrets, or raw provider payloads.
- Keep booking, payment, order mutation, multi-agent delegation, semantic vector retrieval, and model routing outside this change.

## Capabilities

### New Capabilities

- `agent-evaluation`: Repeatable offline regression scenarios and quality assertions for agent behavior.
- `structured-itinerary`: Strictly validated itinerary output and backward-compatible streaming delivery.
- `durable-conversations`: Persistent conversations, messages, agent runs, and tool-call state.
- `profile-access-control`: Production principal authentication and ownership enforcement for profiles and conversations.
- `resilient-tool-execution`: Bounded, observable, cancellation-aware execution of read-only tools.
- `agent-observability`: Privacy-safe operational metrics and run diagnostics.

### Modified Capabilities

None. Existing changes have not yet been archived into main specs; this change preserves their public demo behavior and introduces additive production contracts.

## Impact

- Backend models, configuration, repositories, service wiring, API dependencies, agent orchestration, tool routing, and SSE payloads.
- SQLite schema and runtime data lifecycle.
- Backend unit, contract, API, and evaluation tests; frontend types and reducer tests only where itinerary or diagnostic event fields are extended.
- README, architecture, environment examples, readiness checks, and verification scripts.
- New runtime configuration for authentication, persistence, retry/concurrency limits, and metrics retention. Production deployments must provide an authentication secret or trusted identity configuration.
