## ADDED Requirements

### Requirement: Validated bundled knowledge corpus
The system SHALL load bundled Markdown knowledge documents at startup and SHALL validate stable IDs, titles, source URLs, update dates, metadata, non-empty content, uniqueness, and configured size limits.

#### Scenario: Valid corpus becomes ready
- **WHEN** all bundled documents satisfy the schema
- **THEN** the knowledge readiness check reports ready and the documents are indexed

#### Scenario: Malformed corpus fails closed
- **WHEN** a document is missing required metadata, duplicates an ID, or exceeds a limit
- **THEN** startup reports the knowledge component as not ready and does not expose an incomplete index

### Requirement: Chinese BM25 knowledge search
The system SHALL expose `search_travel_knowledge` as a local model-visible tool, SHALL use Chinese tokenization and BM25 ranking, and SHALL return no more than the configured number of positive matches.

#### Scenario: Relevant destination query
- **WHEN** the tool receives a query matching a bundled destination or topic
- **THEN** it returns ranked hits with stable citation ID, title, excerpt, source URL, and update date

#### Scenario: No relevant document
- **WHEN** no indexed document has a positive match
- **THEN** the tool returns an empty hit list and the agent does not invent knowledge

#### Scenario: Invalid query
- **WHEN** the query is empty or exceeds its length limit
- **THEN** the tool returns a typed validation failure without searching

### Requirement: Traceable knowledge citations
The agent SHALL preserve citation identifiers from successful knowledge results, SHALL deduplicate citations used during a turn, and SHALL emit them through one `citations` event before the terminal event.

#### Scenario: Knowledge answer includes citations
- **WHEN** a successful knowledge search contributes to an answer
- **THEN** the answer uses matching `[K<n>]` markers and the stream includes the corresponding citation metadata

#### Scenario: Tool result is sanitized
- **WHEN** knowledge search completes
- **THEN** browser-visible tool details and citations exclude database paths, full raw documents, prompts, and credentials

### Requirement: Educational data disclosure
The system SHALL label bundled knowledge as educational material and SHALL expose its source and update date without presenting it as live operational data.

#### Scenario: Citation is displayed
- **WHEN** the frontend renders a knowledge citation
- **THEN** it displays the source link, update date, and educational-data indication
