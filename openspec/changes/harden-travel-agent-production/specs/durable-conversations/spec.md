## ADDED Requirements

### Requirement: Durable conversation history
The system SHALL persist conversations and ordered messages so they survive application restart until expiry.

#### Scenario: Restart recovery
- **WHEN** the application restarts before a non-expired conversation is accessed
- **THEN** its profile binding and ordered message history are restored

### Requirement: Durable run lifecycle
The system SHALL persist each agent run with a stable identifier, conversation owner, start time, terminal status, and safe failure class.

#### Scenario: Successful streamed turn
- **WHEN** a streamed response completes
- **THEN** the run is marked succeeded and the assistant message is persisted atomically with its terminal state

#### Scenario: Cancelled streamed turn
- **WHEN** the client disconnects
- **THEN** the run is marked cancelled without persisting an incomplete assistant response as complete

### Requirement: Bounded history
The system SHALL enforce configured expiry and maximum message history consistently in persistent storage.

#### Scenario: Expired conversation
- **WHEN** a conversation is older than the configured TTL
- **THEN** it is unavailable and eligible for deletion
