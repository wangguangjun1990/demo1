## Why

Java developers learning agent development need a focused, observable example that demonstrates how a model coordinates a local tool, a reusable skill, and an external MCP service. A travel-planning assistant provides a concrete scenario where weather data and authoritative map routing must be combined without letting the model invent operational facts.

## What Changes

- Add a React and TypeScript chat interface with streamed answers, visible tool activity, cancellation, retry, and structured itinerary presentation.
- Add a Python FastAPI backend that owns conversations, model orchestration, SSE streaming, secrets, and external integrations.
- Integrate `gpt-5.6-sol` with `high` reasoning effort through the OpenAI Responses API, with a startup capability check and explicit failure when the configured account cannot access the model.
- Add a local weather tool as the only weather source exposed to the model.
- Connect to the official Amap MCP Server for place lookup, geocoding, distance calculation, and route planning.
- Restrict Amap MCP exposure with an explicit allowlist so its weather capability cannot bypass the local weather tool.
- Add a trip-planning skill that defines clarification, tool-ordering, factuality, and itinerary-output rules.
- Add automated unit, integration, contract, and end-to-end tests for the three principal flows: weather-only, route-only, and combined itinerary planning.

## Capabilities

### New Capabilities

- `streaming-agent-chat`: React chat experience and the FastAPI streaming contract, including lifecycle events, cancellation, errors, and structured itinerary results.
- `travel-agent-orchestration`: Model configuration, conversation execution, skill application, tool routing, and final answer composition.
- `weather-tool`: Local weather lookup with typed inputs, normalized results, validation, and failure handling.
- `amap-mcp-integration`: Secure Amap MCP connectivity and an allowlisted set of place and routing capabilities.

### Modified Capabilities

None.

## Impact

- Introduces separate `frontend` and `backend` applications in the currently empty project.
- Adds React, TypeScript, and a frontend build toolchain; Python, FastAPI, Pydantic, the OpenAI SDK, an MCP client SDK, and an asynchronous HTTP client.
- Adds backend-only configuration for OpenAI, weather-provider, and Amap credentials.
- Defines a versioned SSE event contract between React and FastAPI.
- Depends on OpenAI model entitlement, a weather data provider, and the official Amap MCP Server being available at runtime.
