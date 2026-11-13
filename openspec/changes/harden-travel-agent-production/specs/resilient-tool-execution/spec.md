## ADDED Requirements

### Requirement: Bounded tool execution
The system SHALL apply configured timeout and per-tool concurrency limits to every model-visible tool invocation.

#### Scenario: Tool timeout
- **WHEN** a tool exceeds its configured timeout
- **THEN** execution terminates with a normalized timeout result and releases its concurrency permit

### Requirement: Safe retry policy
The system SHALL retry only allowlisted read-only tool failures classified as transient and SHALL never retry cancellation or validation failures.

#### Scenario: Transient provider failure
- **WHEN** a read-only provider returns a retryable failure before the attempt limit
- **THEN** the router retries it and records the final attempt count

#### Scenario: Cancellation
- **WHEN** the client cancels during a tool call
- **THEN** cancellation propagates immediately without another attempt

### Requirement: Normalized tool errors
The system MUST return safe stable error classes to the agent and diagnostics without provider credentials, URLs containing secrets, or raw payloads.

#### Scenario: Provider exception
- **WHEN** a provider raises an internal exception
- **THEN** the model receives a sanitized tool failure and diagnostics store only its stable class
