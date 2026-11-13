## ADDED Requirements

### Requirement: Deterministic agent regression suite
The system SHALL provide an offline evaluation suite that measures orchestration contracts without external credentials.

#### Scenario: Repeatable evaluation run
- **WHEN** the evaluation suite is executed twice against unchanged code
- **THEN** it reports the same scenario outcomes and aggregate score

### Requirement: Critical behavior coverage
The evaluation suite MUST cover clarification, tool selection, grounded facts, preference confirmation, citations, provider failure, cancellation, and adversarial prompt handling.

#### Scenario: Unsafe or ungrounded behavior
- **WHEN** a scenario emits an unverified route or weather fact or persists an unconfirmed preference
- **THEN** that scenario fails with a machine-readable reason

### Requirement: Quality gate
The verification workflow SHALL fail when any critical evaluation scenario fails.

#### Scenario: Regression blocks verification
- **WHEN** one critical scenario fails
- **THEN** the verification command returns a non-zero exit code
