## ADDED Requirements

### Requirement: Canonical itinerary schema
The system SHALL validate itinerary data against an application-owned schema containing the date and ordered itinerary items with time, place, transport mode, duration, weather note, and map link fields.

#### Scenario: Valid itinerary
- **WHEN** the model returns an object conforming to the itinerary schema
- **THEN** the backend emits one typed `itinerary` event containing the validated object

#### Scenario: Invalid itinerary
- **WHEN** itinerary data violates the schema
- **THEN** the backend omits the itinerary event and does not expose unvalidated structured data

### Requirement: Natural language remains streamable
The system SHALL stream user-facing answer text independently of optional structured itinerary data.

#### Scenario: Non-planning answer
- **WHEN** a response contains no itinerary
- **THEN** text streaming completes normally without requiring an itinerary object
