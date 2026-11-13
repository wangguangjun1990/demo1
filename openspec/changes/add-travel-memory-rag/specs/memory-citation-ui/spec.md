## ADDED Requirements

### Requirement: Persistent browser profile
The frontend SHALL store the effective profile UUID locally, SHALL send it when creating later conversations, and SHALL replace the stored value when the backend returns a different effective profile.

#### Scenario: Browser reload reuses profile
- **WHEN** the page reloads after a profile was created
- **THEN** the next conversation request includes the locally stored profile identifier

#### Scenario: Backend replaces invalid profile
- **WHEN** the backend returns a different effective profile identifier
- **THEN** the frontend replaces the local value with the returned identifier

### Requirement: Preference controls
The frontend SHALL show saved preferences and pending suggestions, SHALL provide Save and Ignore actions for each suggestion, and SHALL provide single-delete and clear-all controls for stored preferences.

#### Scenario: Save suggestion
- **WHEN** the user selects Save on a pending suggestion
- **THEN** the frontend persists it, refreshes saved preferences, and removes the pending suggestion

#### Scenario: Ignore suggestion
- **WHEN** the user selects Ignore
- **THEN** the suggestion is removed locally without a write request

#### Scenario: Delete stored memory
- **WHEN** the user deletes one preference or clears all
- **THEN** the preference panel reflects the successful backend state

### Requirement: Applied-memory and citation visibility
The frontend SHALL render the preferences applied to the active turn and the citations emitted for knowledge-derived answers without mixing either into assistant-authored message text.

#### Scenario: Applied memory arrives
- **WHEN** the stream emits `memory_context`
- **THEN** the context sidebar lists the applied preference labels and values for that turn

#### Scenario: Citations arrive
- **WHEN** the stream emits `citations`
- **THEN** the sidebar renders ordered citation cards whose identifiers correspond to answer markers

### Requirement: Stream compatibility
The frontend SHALL handle the three new version-1 events while preserving duplicate-event rejection, monotonic sequence handling, cancellation, retries, and existing weather, route, and itinerary rendering.

#### Scenario: Duplicate new event
- **WHEN** a memory or citation event repeats an event ID or stale sequence number
- **THEN** the frontend ignores it using the existing stream safeguards

#### Scenario: Existing flow has no memory or citations
- **WHEN** a weather or route response emits none of the new events
- **THEN** the existing conversation and itinerary experience remains functional
