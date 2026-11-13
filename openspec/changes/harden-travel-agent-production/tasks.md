## 1. Evaluation Baseline

- [x] 1.1 Add deterministic evaluation scenario fixtures and result models
- [x] 1.2 Implement the offline evaluation runner and contract assertions
- [x] 1.3 Add the evaluation suite to the verification workflow and document its output

## 2. Structured Itinerary

- [x] 2.1 Add canonical Pydantic itinerary models and strict validation tests
- [x] 2.2 Replace permissive markdown extraction with validated itinerary handling in real and demo agents
- [x] 2.3 Preserve the typed SSE and frontend itinerary contract with regression coverage

## 3. Durable Runtime State

- [x] 3.1 Add runtime database configuration and idempotent SQLite schema for conversations, messages, runs, and tool calls
- [x] 3.2 Implement an asynchronous durable conversation repository with TTL and history bounds
- [x] 3.3 Persist run success, failure, and cancellation lifecycle from the streaming API
- [x] 3.4 Add restart, ordering, expiry, and lifecycle tests

## 4. Access Control

- [x] 4.1 Add principal models, signed bearer-token verification, and production configuration validation
- [x] 4.2 Bind conversations and profiles to principals and enforce ownership in API handlers
- [x] 4.3 Preserve explicit anonymous demo behavior and add authentication/isolation tests

## 5. Resilient Tools

- [x] 5.1 Add tool execution policy configuration and normalized safe error classes
- [x] 5.2 Apply timeouts, per-tool concurrency limits, retry classification, and cancellation propagation in ToolRouter
- [x] 5.3 Persist tool attempt, outcome, and latency diagnostics and add deterministic tests

## 6. Agent Observability

- [x] 6.1 Collect model iterations, latency, finish status, and token usage into run diagnostics
- [x] 6.2 Add privacy-safe structured logging and an owner-scoped run diagnostic endpoint
- [x] 6.3 Add redaction and diagnostic contract tests

## 7. Documentation And Verification

- [x] 7.1 Update environment examples, README, architecture, API, migration, and production-boundary documentation
- [x] 7.2 Run backend tests, lint, type checking, frontend tests, build, Playwright, and offline evaluations
