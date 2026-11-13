## ADDED Requirements

### Requirement: Agent run diagnostics
The system SHALL record run status, model, iteration count, latency, and provider token usage when available.

#### Scenario: Completed model response
- **WHEN** a model response reports usage
- **THEN** the run aggregates input, output, and total token counts without storing the prompt in diagnostic fields

### Requirement: Tool diagnostics
The system SHALL record tool name, activity identifier, status, attempts, and latency for each invocation.

#### Scenario: Retried tool succeeds
- **WHEN** a tool succeeds after a retry
- **THEN** its diagnostic record is successful with the actual attempt count and total latency

### Requirement: Privacy-safe operational output
Operational logs and diagnostic APIs MUST use redacted metadata and MUST NOT expose prompts, message content, raw tool arguments, raw results, secrets, or credential-bearing URLs.

#### Scenario: Diagnostic inspection
- **WHEN** an operator inspects a failed run
- **THEN** only stable identifiers, timings, counters, status, and safe error classes are available
