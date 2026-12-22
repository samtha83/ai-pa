# Feature: Summary Persistence Layer

- **Phase:** Phase 3: Session Summary Workflow
- **Feature ID:** phase3-feature5
- **Status:** Ready to Complete
- **Source plan:** docs/mvp-build-plan.md

## Goal

Persist generated session summaries and their status transitions, retain approved summary versions, and maintain traceability from each summary to its originating session input.

## Non-Goals

- Generating summary text.
- Implementing the provider-facing review interface.
- Building a general-purpose version-control or event-sourcing system.

## Why This Matters

Durable summaries and source links let providers return to the result after a refresh, distinguish drafts from approved versions, and verify which session input produced each record.

## Prerequisites

- Phase 1 SQLite and migration support are available.
- `phase3-feature1-session-input-model.md` is complete.
- `phase3-feature3-summary-generation.md` has defined the structured draft contract.

## Technical Solution

Add summary persistence using the project's existing SQLAlchemy, migration, repository, and service patterns. Store the structured content, owning provider and client, originating session-input reference, status, timestamps, and approved-version information. Enforce provider scope and valid status transitions in the service/repository boundary, and keep the approved version retrievable independently from an editable draft.

## Implementation Steps

### Step 1: Define summary and version records

- **What to do:** Model summary content, ownership, source input, status, and approved version history.
- **Where:** `backend/app/models/` and the backend migration directory.
- **How:** Follow existing relational constraints and timestamp conventions; ensure source input and client/provider ownership remain consistent.
- **Done when:** A migration can create the required records and preserve traceability to the input.

### Step 2: Add provider-scoped summary persistence operations

- **What to do:** Add operations to save drafts, retrieve summaries, record status transitions, and retrieve approved versions.
- **Where:** `backend/app/repositories/` and the related backend service layer.
- **How:** Validate ownership and transition eligibility before mutating persisted models; prevent cross-provider reads and updates.
- **Done when:** Each operation enforces scope and returns the persisted representation.

### Step 3: Add persistence and transition tests

- **What to do:** Test summary creation, draft updates, approval-version retention, source linkage, and invalid transitions.
- **Where:** `backend/tests/`.
- **How:** Use isolated SQLite tests and verify no partial update occurs when a supplied field or transition is invalid.
- **Done when:** Tests prove draft and approved records remain distinguishable and source references are intact.

## Interface and Data Contracts

- A summary belongs to a provider and client and references its originating session input.
- Summary status transitions are explicit and validated.
- Approved summary versions are preserved and retrievable.
- Reads and writes derive provider scope from authenticated context.

## Verification

1. Run `cd backend && pytest`.
2. Persist and retrieve a draft, then approve a version and verify it remains available as the approved version.
3. Verify source-input traceability and cross-provider denial.
4. Verify invalid transitions and invalid updates leave persisted state unchanged.

## Acceptance Criteria

- [x] Summary records persist structured content, ownership, status, timestamps, and source-input references.
- [x] Status transitions are validated and cannot cause partial mutation.
- [x] Approved summary versions remain distinguishable and retrievable.
- [x] Persistence operations enforce provider scope.

## Out of Scope

- Summary generation logic and model integration.
- Review UI and client-facing presentation.
- Full audit infrastructure beyond the events required by the approval workflow.

## Notes

Keep the persistence model specific to the MVP summary workflow. Avoid introducing a generic versioning framework unless existing project conventions require it.

## Implementation Verification

- Applied Alembic migration `0006_summary_review_approval`; local migration is at the head `0006_summary_review_approval`.
- Verified provider-scoped summary creation, immutable version retention, draft/rejected/approved transitions, source-input foreign keys, approval audit records, and cross-provider denial.
- Added direct repository coverage for retrieving the exact approved version and denying retrieval across providers.
- Focused summary review and migration tests: 9 passed.
- Full backend suite: 86 passed.
- Migration upgrade/downgrade/upgrade round trip: passed.
- `/feature test` rerun: focused summary/migration tests 9 passed; full backend suite 86 passed.
- Final review: **Ready to complete**; no blocking defects found.
