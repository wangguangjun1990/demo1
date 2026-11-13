## ADDED Requirements

### Requirement: Backend-only Amap MCP connection
The backend SHALL connect to the official Amap MCP Server through Streamable HTTP using the Python MCP SDK. The Amap credential and credential-bearing endpoint MUST remain server-side and MUST NOT be returned to the browser, model context, stream, or logs.

#### Scenario: Establish MCP session
- **WHEN** valid Amap configuration is supplied at startup
- **THEN** the backend establishes an MCP session and exposes only sanitized connection health to readiness checks

### Requirement: Fail-closed MCP tool allowlist
The MCP adapter SHALL discover server tools and compare their exact names and input schemas with a reviewed allowlist. It SHALL register only approved geocoding, place-search, distance, and route-planning tools and MUST exclude weather and every unknown tool.

#### Scenario: Server exposes extra tools
- **WHEN** MCP discovery returns approved map tools plus weather or newly added tools
- **THEN** only approved exact-name tools are registered with the agent

#### Scenario: Required tool is missing or incompatible
- **WHEN** an allowlisted tool is absent or its input schema is incompatible with the reviewed contract
- **THEN** readiness fails with a sanitized MCP schema-mismatch error

### Requirement: Place resolution capabilities
The agent SHALL be able to use approved MCP tools to geocode an address, search for a named point of interest, retrieve place details, and calculate distance when those operations are needed for a route or itinerary.

#### Scenario: Resolve itinerary locations
- **WHEN** a user supplies unambiguous named attractions and an origin
- **THEN** the backend obtains validated place identities and coordinates through approved MCP tools before requesting routes

### Requirement: Route planning capabilities
The agent SHALL be able to request available walking, driving, and public-transit routes through approved MCP tools. Route results SHALL be normalized into origin, destination, mode, distance, estimated duration, steps or summary, provenance, and an external map link when provided.

#### Scenario: Plan a public-transit route
- **WHEN** the user requests public transit between two resolved places
- **THEN** the backend returns a validated transit result derived from the approved MCP tool and labels the estimate as an Amap result

### Requirement: Ambiguous MCP place results
The MCP adapter SHALL preserve enough candidate identity, city, district, address, and coordinates for the agent to detect materially ambiguous places. It MUST NOT silently select the first candidate when multiple results are plausible.

#### Scenario: Multiple matching stations
- **WHEN** place search returns multiple plausible stations with different locations
- **THEN** the adapter returns the candidates and the agent requests user clarification before route planning

### Requirement: MCP timeout, cancellation, and failure handling
Every MCP operation SHALL use a finite timeout and support cancellation. The adapter SHALL convert transport errors, rate limits, malformed results, and server failures into typed sanitized failures without leaking credentials or raw internal errors.

#### Scenario: Client cancels during route planning
- **WHEN** the frontend aborts the stream while an MCP route call is active
- **THEN** the backend cancels the MCP operation and does not emit a successful route result afterward

#### Scenario: MCP server is unavailable
- **WHEN** the Amap MCP Server cannot be reached
- **THEN** the agent reports that map-backed planning is unavailable and does not invent route facts

