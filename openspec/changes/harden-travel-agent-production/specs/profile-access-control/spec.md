## ADDED Requirements

### Requirement: Production authentication
The system MUST require a validated principal for conversation and preference APIs when demo mode is disabled.

#### Scenario: Missing production credentials
- **WHEN** an unauthenticated production request accesses a protected API
- **THEN** the system returns 401 without revealing whether the resource exists

### Requirement: Resource ownership
The system SHALL bind profiles and conversations to the authenticated subject and enforce that binding for every read and mutation.

#### Scenario: Cross-subject access
- **WHEN** one principal requests another principal's profile or conversation
- **THEN** the system returns 404 or 403 without returning resource data

### Requirement: Explicit anonymous demo mode
The system SHALL retain anonymous local access only while demo mode is enabled and SHALL label that mode as non-authorizing.

#### Scenario: Demo request
- **WHEN** demo mode is enabled and no credentials are supplied
- **THEN** the request runs under the local demo principal
