## 1. Project Foundation

- [x] 1.1 Scaffold the Python backend with FastAPI, Pydantic settings, asynchronous HTTP, OpenAI, MCP, lint, type-check, and test dependencies
- [x] 1.2 Scaffold the React TypeScript frontend with development, production build, lint, component-test, and end-to-end test commands
- [x] 1.3 Define backend configuration models and a redacted example environment file for OpenAI, weather, Amap MCP, CORS, timeout, history, and loop-limit settings
- [x] 1.4 Implement live and ready health endpoints that aggregate model, skill, weather, and MCP dependency status without exposing secrets
- [x] 1.5 Add shared developer commands and documentation for starting, testing, linting, and building both applications

## 2. Streaming and Conversation Backend

- [x] 2.1 Define versioned Pydantic models for every SSE envelope and payload, including identifiers and monotonic sequence numbers
- [x] 2.2 Implement the bounded, expiring in-memory conversation repository behind a storage interface and test cross-conversation isolation
- [x] 2.3 Implement conversation creation and streamed-message endpoints with validation, no-cache/no-buffer headers, and heartbeat support
- [x] 2.4 Implement the backend turn state machine so successful streams end once, failed streams emit a sanitized error, and unknown conversations avoid upstream calls
- [x] 2.5 Propagate client disconnect and cancellation through the active agent turn and add cancellation regression tests
- [x] 2.6 Add contract tests for event ordering, incremental text, tool status, structured itinerary, terminal events, and secret-free payloads

## 3. Local Weather Tool

- [x] 3.1 Implement normalized weather request, result, provenance, and typed failure models
- [x] 3.2 Implement the initial weather-provider adapter, including internal location resolution, forecast-horizon checks, finite timeouts, and response validation
- [x] 3.3 Implement the model-visible `query_weather` local tool with city or district and ISO-date validation
- [x] 3.4 Ensure provider credentials and raw responses remain internal and add log and event redaction tests
- [x] 3.5 Add deterministic tests for valid forecasts, empty locations, invalid dates, unsupported horizons, timeouts, rate limits, and malformed provider responses

## 4. Amap MCP Integration

- [x] 4.1 Implement the backend-only Streamable HTTP MCP client lifecycle using the Python MCP SDK and cancellation-aware timeouts
- [x] 4.2 Discover the live Amap MCP inventory with supplied credentials, review the exact tool names and schemas, and commit the minimal geocoding, place, distance, and route allowlist
- [x] 4.3 Implement fail-closed discovery validation so unknown tools and every weather capability remain unregistered and missing required tools make readiness fail
- [x] 4.4 Implement validated adapters that normalize place candidates, place details, distances, walking routes, driving routes, and public-transit routes
- [x] 4.5 Preserve candidate identity and address data needed for ambiguity handling and preserve Amap provenance and external map links when supplied
- [x] 4.6 Convert MCP transport, rate-limit, malformed-response, schema-drift, timeout, and cancellation failures into sanitized typed outcomes
- [x] 4.7 Add fake-MCP contract tests for allowlisting, weather exclusion, schema mismatch, place ambiguity, each supported route mode, failures, and cancellation

## 5. Skill and Agent Orchestration

- [x] 5.1 Create the `trip-planner` skill with clarification, source ownership, tool sequencing, factuality, failure, and structured-output rules
- [x] 5.2 Implement startup skill loading and validation and test missing, malformed, and valid skill states
- [x] 5.3 Implement the OpenAI Responses API adapter fixed to `gpt-5.6-sol` and `high`, including access validation and an explicit no-fallback failure
- [x] 5.4 Implement the `ToolRouter` that exposes exactly the local weather tool and reviewed Amap MCP allowlist and validates every invocation
- [x] 5.5 Implement the bounded model-tool loop with streamed text translation, tool status events, validated tool outputs, and cancellation propagation
- [x] 5.6 Implement clarification handling for missing trip inputs and materially ambiguous place candidates
- [x] 5.7 Implement validated structured itinerary output with times, places, transport modes, durations, weather notes, and provenance-backed facts
- [x] 5.8 Add orchestration contract tests proving weather-only, route-only, combined itinerary, ambiguity, tool failure, invalid call, and loop-limit behavior

## 6. React Streaming Experience

- [x] 6.1 Implement the typed frontend API client for conversation creation and POST response-stream parsing with duplicate and out-of-order event protection
- [x] 6.2 Implement the chat state reducer for idle, connecting, thinking, tool-running, streaming, completed, failed, and cancelled states
- [x] 6.3 Build the responsive conversation transcript, composer, send, stop, and retry interactions with accessible focus and keyboard behavior
- [x] 6.4 Render incremental assistant text without layout jumps or duplicated content
- [x] 6.5 Render local-tool and MCP execution activity from sanitized events without exposing hidden reasoning
- [x] 6.6 Render structured itinerary times, locations, route modes, durations, weather notes, and external Amap links alongside the transcript
- [x] 6.7 Add component tests for event handling, streaming text, tool activity, cancellation, failure, retry, and itinerary rendering

## 7. Security and Operational Guardrails

- [x] 7.1 Configure restrictive CORS, request-size limits, provider timeouts, history limits, and agent iteration limits
- [x] 7.2 Add structured logging with correlation identifiers, latency and tool-count metrics, and centralized credential and URL-query redaction
- [x] 7.3 Add automated checks proving OpenAI, weather, and Amap secrets never appear in browser payloads, model-visible tool output, SSE events, or logs
- [x] 7.4 Document reverse-proxy requirements for unbuffered SSE and configure production headers accordingly

## 8. End-to-End Verification

- [x] 8.1 Create deterministic fake OpenAI, weather, and MCP services for local integration and browser tests
- [x] 8.2 Add end-to-end coverage for weather-only, route-only, weather-aware itinerary, ambiguous place clarification, upstream failure, and user cancellation flows
- [x] 8.3 Verify frontend production build, backend lint and type checks, unit tests, contract tests, and end-to-end tests in one repeatable command
- [x] 8.4 Add credential-gated live smoke tests for model access, one weather lookup, Amap discovery, place search, and one route without logging sensitive values
- [x] 8.5 Document setup, credential provisioning, architecture boundaries, tool inventory, skill behavior, test commands, known limitations, and troubleshooting
