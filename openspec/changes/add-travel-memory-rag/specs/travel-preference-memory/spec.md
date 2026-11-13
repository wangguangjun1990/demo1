## ADDED Requirements

### Requirement: Anonymous profile lifecycle
The system SHALL associate each conversation with one validated UUID profile identifier, SHALL return the effective profile identifier when creating a conversation, and SHALL continue to accept conversation creation without a request body.

#### Scenario: New browser creates a profile
- **WHEN** a conversation is created without a profile identifier
- **THEN** the backend generates a UUID and returns it with the conversation identifier

#### Scenario: Existing browser reuses a profile
- **WHEN** a conversation is created with a valid previously returned profile identifier
- **THEN** the conversation is associated with that same profile identifier

#### Scenario: Invalid profile is replaced
- **WHEN** a conversation is created with a malformed profile identifier
- **THEN** the backend generates and returns a new valid profile identifier without failing the request

### Requirement: Durable fixed-category preferences
The system SHALL persist preferences in SQLite across repository and service restarts, SHALL isolate records by profile identifier, and SHALL accept only the configured preference keys and bounded values.

#### Scenario: Preference survives restart
- **WHEN** a valid preference is saved and the repository is reopened against the same database
- **THEN** the preference remains available for that profile

#### Scenario: Profiles remain isolated
- **WHEN** two profiles store values for the same preference key
- **THEN** each profile receives only its own value

#### Scenario: Invalid preference is rejected
- **WHEN** a client submits an unknown key or an oversized or malformed value
- **THEN** the backend rejects the request without changing stored preferences

### Requirement: User-confirmed memory suggestions
The agent SHALL emit a structured suggestion for an explicit travel preference, MUST NOT persist the suggestion automatically, and SHALL persist it only after the user calls the confirmation API.

#### Scenario: Suggestion remains pending
- **WHEN** the agent identifies an explicit preference in a message
- **THEN** a `memory_suggestion` event is streamed and the stored profile remains unchanged

#### Scenario: User confirms a suggestion
- **WHEN** the user saves a valid pending suggestion
- **THEN** the backend upserts the preference and returns the normalized stored value

#### Scenario: User ignores a suggestion
- **WHEN** the user ignores a pending suggestion
- **THEN** no preference write occurs

### Requirement: Memory application and removal
The system SHALL load saved preferences at the start of each turn, SHALL expose applied entries through `memory_context`, and SHALL let the user delete one preference or clear all preferences.

#### Scenario: New conversation uses saved memory
- **WHEN** a new conversation uses a profile with saved preferences
- **THEN** those preferences are provided as controlled agent context and listed in `memory_context`

#### Scenario: Delete one preference
- **WHEN** the user deletes a stored preference key
- **THEN** that key is absent from later reads and turns while other keys remain

#### Scenario: Clear all preferences
- **WHEN** the user clears a profile's preferences
- **THEN** later reads and turns contain no saved preferences for that profile
