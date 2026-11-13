## 1. Runtime Foundation

- [x] 1.1 Add SQLite, knowledge-directory, and retrieval configuration plus runtime-data ignore rules and backend dependencies
- [x] 1.2 Add validated bundled Markdown knowledge documents with educational labels, sources, and update dates

## 2. Preference Memory

- [x] 2.1 Implement fixed preference models and the asynchronous SQLite repository with idempotent schema creation
- [x] 2.2 Add repository tests for persistence, profile isolation, validation, concurrent upserts, single deletion, and clear-all

## 3. Knowledge Retrieval

- [x] 3.1 Implement document parsing, corpus validation, Chinese tokenization, BM25 ranking, excerpts, and citation models
- [x] 3.2 Implement the `search_travel_knowledge` and `propose_travel_preference` local tools and register them with ToolRouter
- [x] 3.3 Add knowledge and tool tests for ranking, top-K, no matches, invalid queries, malformed corpora, inventory, and sanitized details

## 4. Agent And Streaming

- [x] 4.1 Add profile-aware conversation and agent runtime context plus typed memory and citation SSE events
- [x] 4.2 Inject saved preferences, stream applied memory and pending suggestions, collect citations, and update real and demo agents
- [x] 4.3 Update the trip-planner skill for memory proposals, knowledge retrieval, citation markers, and educational-data disclosure
- [x] 4.4 Add agent and streaming tests for no automatic persistence, memory context, knowledge citations, event order, cancellation, and existing flows

## 5. Profile APIs And Service Wiring

- [x] 5.1 Wire preference and knowledge services, readiness checks, database initialization, and clean shutdown
- [x] 5.2 Extend conversation creation and add list, upsert, single-delete, and clear-all preference endpoints
- [x] 5.3 Add API tests for backwards compatibility, effective profile IDs, validation, persistence actions, isolation, and secret-free responses

## 6. Frontend Experience

- [x] 6.1 Add local profile lifecycle and preference API helpers
- [x] 6.2 Extend frontend types and reducer state for applied memories, suggestions, saved preferences, and citations
- [x] 6.3 Add preference and citation sidebar controls with save, ignore, delete, and clear-all behavior
- [x] 6.4 Add component and Playwright coverage for profile reuse, memory confirmation, cross-conversation application, citations, clearing, and legacy flows

## 7. Documentation And Verification

- [x] 7.1 Update README, architecture documentation, environment example, and API/event documentation
- [x] 7.2 Run backend tests, lint, type-check, frontend tests, lint, production build, and Playwright suites and fix all regressions
