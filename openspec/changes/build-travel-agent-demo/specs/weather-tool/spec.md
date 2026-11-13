## ADDED Requirements

### Requirement: Typed local weather query
The backend SHALL expose one model-visible local weather tool that accepts a city or district and an ISO date. The tool SHALL return a normalized result containing location, forecast date, condition, minimum and maximum temperature, precipitation probability, wind information, provider source, and observation or retrieval time.

#### Scenario: Valid weather forecast
- **WHEN** the model requests weather for a supported location and forecast date
- **THEN** the tool returns a schema-valid normalized result with provenance and no provider-specific response structure

### Requirement: Weather input validation
The weather tool SHALL validate location text, date format, and the configured provider forecast horizon before calling the provider.

#### Scenario: Invalid date
- **WHEN** the requested date is malformed or outside the supported forecast horizon
- **THEN** the tool returns a typed validation failure and does not call the weather provider

#### Scenario: Empty location
- **WHEN** the requested city or district is empty
- **THEN** the tool returns a typed validation failure and does not call the weather provider

### Requirement: Provider isolation and secret handling
Weather-provider authentication, geocoding details, and raw responses SHALL remain inside the backend adapter. Credentials MUST NOT appear in model-visible tool results, streamed events, browser responses, or application logs.

#### Scenario: Authenticated provider request
- **WHEN** the weather adapter calls a provider using a credential
- **THEN** the normalized tool result and all emitted events omit the credential and sanitized logs do not contain it

### Requirement: Honest weather failure behavior
The weather tool SHALL apply a finite timeout, validate provider responses, and return typed unavailable, timeout, rate-limit, or malformed-response failures. It MUST NOT reuse an expired forecast or synthesize weather values as a successful result.

#### Scenario: Provider timeout
- **WHEN** the weather provider does not respond within the configured timeout
- **THEN** the tool returns a timeout failure and the agent explains that current weather data is unavailable

#### Scenario: Malformed provider response
- **WHEN** the provider response lacks required weather fields
- **THEN** the adapter rejects the response and no weather result is presented as verified

### Requirement: Exclusive weather authority
The local weather tool SHALL be the only weather capability registered in the model-visible inventory.

#### Scenario: Inspect available agent tools
- **WHEN** the backend assembles the model-visible tool inventory
- **THEN** it contains the local weather tool and contains no Amap MCP weather tool or other duplicate weather capability

