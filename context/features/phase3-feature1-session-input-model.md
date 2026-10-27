# Feature: Session Input Model

- **Phase:** Phase 3: Session Summary Workflow
- **Feature ID:** phase3-feature1
- **Status:** Completed
- **Source plan:** docs/mvp-build-plan.md

## Goal

Define and persist a provider-scoped session input record that links captured notes or transcript content to a client and tracks how that input is processed.

## Non-Goals

- Building the notes-entry or transcript-upload interface.
- Generating, editing, or approving summaries.
- Integrating external file storage or transcription services.

## Why This Matters

Session inputs are the traceable source for summary drafts. A stable record with ownership, source metadata, and processing status lets later workflow steps safely find and explain the material used to create a summary.

## Prerequisites

- Phase 1 SQLite, database sessions, and migration support are available.
- Phase 2 provider-scoped client records and repository patterns are available.
- The active provider identity is available from the authenticated request context.

## Technical Solution

Add a session-input data model and migration using the existing SQLAlchemy and Alembic patterns. Each record must be associated with its client and provider, distinguish raw text from a file reference, record creation time and processing status, and retain a checksum or reference metadata suitable for tracing the original input. Keep ownership checks consistent with the existing provider-scoped repositories.

## Implementation Steps

### Step 1: Define the session input record

- **What to do:** Add the persisted fields required to identify the client, provider, input type, content or file reference, creation time, processing status, and checksum/reference metadata.
- **Where:** `backend/app/models/` and the backend migration directory.
- **How:** Follow the existing SQLAlchemy model, foreign-key, timestamp, and Alembic conventions. Ensure the record cannot be associated with a client owned by another provider.
- **Done when:** The model and migration can represent both raw text and a file reference without losing their source identity.

### Step 2: Add provider-scoped persistence operations

- **What to do:** Add the narrow repository operations needed to save and retrieve session inputs for a provider and client.
- **Where:** `backend/app/repositories/`.
- **How:** Use the active provider ID in every query; do not accept a request-supplied provider ID as the authority for ownership.
- **Done when:** A provider can retrieve their own input record, while cross-provider access is denied.

### Step 3: Verify model and scoping behavior

- **What to do:** Add focused tests for persistence, input types, timestamps/status defaults, and provider isolation.
- **Where:** `backend/tests/`.
- **How:** Exercise repository operations against the existing isolated SQLite test setup.
- **Done when:** Tests confirm supported input forms persist and a different provider cannot read the record.

## Interface and Data Contracts

- Each input belongs to one client and one provider.
- Input type distinguishes raw text from a file reference.
- Creation time, processing status, and checksum or reference metadata are persisted.
- Provider scope is derived from authenticated context and enforced for reads and writes.

## Verification

1. Run `cd backend && pytest`.
2. Verify that raw-text and file-reference records can be persisted and retrieved by their owning provider.
3. Verify that a different provider cannot retrieve the record and that ownership constraints reject inconsistent client/provider associations.

## Acceptance Criteria

- [x] Session inputs can represent raw text and transcript file references.
- [x] Inputs persist their client, provider, creation timestamp, processing status, and checksum or reference metadata.
- [x] Repository access is provider-scoped and covered by regression tests.

## Out of Scope

- User-facing note capture or file upload.
- Summary generation and review.
- External transcription, storage, or file-scanning services.

## Notes

File content and file references are different input forms; preserve the distinction rather than treating an uploaded transcript as plain text without source metadata. Apply the repository's existing validation and local-storage conventions.
