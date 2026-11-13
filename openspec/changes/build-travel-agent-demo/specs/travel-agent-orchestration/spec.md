## ADDED Requirements

### Requirement: Fixed model and reasoning configuration
The backend SHALL request model `gpt-5.6-sol` with reasoning effort `high`. It MUST NOT silently substitute another model or reasoning level when access is unavailable.

#### Scenario: Configured model is available
- **WHEN** startup validation confirms the configured account can access `gpt-5.6-sol`
- **THEN** the backend reports ready and uses `high` reasoning effort for agent turns

#### Scenario: Configured model is unavailable
- **WHEN** startup validation cannot confirm access to `gpt-5.6-sol`
- **THEN** the backend reports a sanitized not-ready condition and rejects chat turns without selecting a fallback model

### Requirement: Trip-planning skill application
The backend SHALL load and validate the versioned `trip-planner` skill at startup and compose its instructions into travel-agent turns. The skill SHALL define required clarification, source ownership, tool sequencing, factuality, and itinerary-output rules.

#### Scenario: Skill loads successfully
- **WHEN** the skill exists and contains all required policy sections
- **THEN** travel-agent turns execute with the skill instructions applied

#### Scenario: Skill is missing or malformed
- **WHEN** the skill cannot be loaded or fails validation
- **THEN** the backend reports not ready and does not serve travel-agent turns

### Requirement: Policy-controlled tool routing
The agent SHALL receive tools only through a backend `ToolRouter`. The router SHALL expose the local weather tool for weather facts and the approved Amap MCP tools for place and route facts.

#### Scenario: Weather-only request
- **WHEN** the user asks only for weather in a sufficiently identified location and date
- **THEN** the agent calls the local weather tool and does not call Amap MCP

#### Scenario: Route-only request
- **WHEN** the user asks for a route between sufficiently identified places without requesting weather-sensitive planning
- **THEN** the agent calls approved Amap MCP tools and does not call the local weather tool

#### Scenario: Weather-aware itinerary request
- **WHEN** the user asks for an itinerary whose ordering depends on weather and travel time
- **THEN** the agent obtains weather through the local tool and place and route facts through approved Amap MCP tools before composing the answer

### Requirement: Clarification before ambiguous execution
The agent SHALL request clarification when required dates, origins, destinations, travel modes, or place identities cannot be determined safely. It MUST NOT choose among materially ambiguous places without user confirmation.

#### Scenario: Ambiguous place name
- **WHEN** a place search returns multiple plausible locations that would change the route
- **THEN** the agent presents concise choices and waits for clarification before route planning

### Requirement: Tool-grounded operational facts
The agent MUST derive weather conditions, coordinates, distances, durations, and route details from successful tool results. When required evidence is missing or stale, it SHALL disclose the limitation rather than estimate or fabricate the value.

#### Scenario: Required route tool fails
- **WHEN** route planning fails and no validated route result is available
- **THEN** the final response states that the route could not be verified and omits invented distance and duration values

### Requirement: Bounded agent execution
The backend SHALL limit model-tool iterations, validate every tool request against its schema, and stop the turn with a typed error when the limit is exceeded or a request remains invalid after correction handling.

#### Scenario: Repeated tool-call loop
- **WHEN** the model continues requesting tools beyond the configured maximum iteration count
- **THEN** the backend terminates the turn, emits a safe error, and does not continue external calls

### Requirement: Conversation context isolation
The backend SHALL preserve bounded context for each active conversation and SHALL NOT mix messages or tool results between conversations. Initial context storage MAY be in process but MUST expire and enforce a maximum retained history.

#### Scenario: Concurrent conversations
- **WHEN** two clients send messages in different conversations concurrently
- **THEN** each model turn receives only its own conversation history and tool results

