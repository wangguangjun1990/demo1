## ADDED Requirements

### Requirement: Conversation-based chat API
The system SHALL provide an API to create a conversation and an API to submit a user message within that conversation. The backend SHALL associate each streamed response and tool event with the correct conversation and message identifiers.

#### Scenario: Start a conversation and send a message
- **WHEN** a client creates a conversation and submits a valid user message
- **THEN** the backend starts one agent turn and identifies every emitted event with that conversation and message

#### Scenario: Unknown conversation
- **WHEN** a client submits a message for a conversation that does not exist or has expired
- **THEN** the backend rejects the request with a stable not-found error and does not call the model or any tool

### Requirement: Versioned streaming event contract
The message API SHALL return a `text/event-stream` response containing versioned application events. Every event SHALL include an event type, event identifier, monotonically increasing sequence number, conversation identifier, message identifier, and type-specific payload.

#### Scenario: Successful streamed answer
- **WHEN** an agent turn completes successfully
- **THEN** the stream emits `message_start`, zero or more tool and text events, and exactly one `message_end` in sequence order

#### Scenario: Incremental text rendering
- **WHEN** the backend receives model text deltas
- **THEN** it emits ordered `text_delta` events that the React client appends without replacing already rendered content

### Requirement: Safe tool activity visibility
The system SHALL expose `tool_start` and `tool_result` events using display-safe tool names, source categories, status, and sanitized summaries. It MUST NOT expose model chain-of-thought, credentials, raw MCP connection URLs, system prompts, or unrestricted provider payloads.

#### Scenario: Combined trip request
- **WHEN** an agent turn calls the local weather tool and an Amap MCP route tool
- **THEN** the UI shows distinct local-tool and MCP activity states without receiving secrets or hidden reasoning

### Requirement: Client cancellation
The React client SHALL allow the user to stop an active response. The backend MUST propagate a disconnected or cancelled stream to active model, HTTP, and MCP operations and SHALL finish the turn with a cancelled state rather than a successful completion.

#### Scenario: User stops generation
- **WHEN** the user activates stop while a response or tool call is in progress
- **THEN** the client aborts the request, active backend work is cancelled, and the partial assistant message is marked cancelled

### Requirement: Stream failure and retry behavior
The stream SHALL emit a sanitized `error` event for recoverable turn failures and then close without emitting `message_end`. The client SHALL retain the original user message and offer a retry that creates a new message attempt rather than duplicating the completed content of the failed attempt.

#### Scenario: Upstream failure after streaming begins
- **WHEN** the model or a required tool fails after `message_start`
- **THEN** the client receives a typed error, leaves already received text visible as incomplete, and can retry the turn

### Requirement: Structured itinerary presentation
The backend SHALL emit a validated `itinerary` event when a trip-planning turn produces structured itinerary data. The React client SHALL render itinerary times, places, transport modes, estimated durations, and weather notes while retaining the natural-language answer in the transcript.

#### Scenario: Completed itinerary
- **WHEN** the agent returns a valid itinerary after obtaining required tool evidence
- **THEN** the UI renders the itinerary as structured content and the streamed answer remains available in the conversation

