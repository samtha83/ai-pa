# Feature: Summary Review and Approval Workflow

- **Phase:** Phase 3: Session Summary Workflow
- **Feature ID:** phase3-feature4
- **Status:** Completed
- **Source plan:** docs/mvp-build-plan.md

## Goal

Give providers a review workflow to inspect, edit, regenerate, save, reject, or approve a generated session-summary draft, recording an audit event when it is approved.

## Non-Goals

- Automatically approving a generated draft.
- Generating action plans or scheduling follow-up.
- Sending summary content to clients or external systems.

## Why This Matters

The provider must remain in control of content derived from session notes. A clear review and approval workflow makes that control visible and ensures approval is an explicit, auditable action.

## Prerequisites

- `phase3-feature3-summary-generation.md` is complete.
- `phase3-feature5-summary-persistence.md` is complete or its persistence contract is implemented in coordination.
- The existing authenticated provider and client UI patterns are available.

## Technical Solution

Add a summary review interface and authenticated operations for editing a draft, requesting regeneration, saving a draft, rejecting it, and approving it. Enforce provider scope and legal status transitions in the backend, not only in the UI. Approval must persist the approved version and record an audit event; rejected or saved drafts must not appear as approved.

## Implementation Steps

### Step 1: Define review actions and status transitions

- **What to do:** Specify allowed actions and transitions for draft, rejected, and approved summaries.
- **Where:** Backend summary schemas and service layer.
- **How:** Make approval an explicit provider action; reject invalid transitions and stale or out-of-scope summary IDs.
- **Done when:** Tests cover each allowed transition and reject disallowed transitions.

### Step 2: Implement edit, save, reject, regenerate, and approve operations

- **What to do:** Connect each provider review action to the backend workflow.
- **Where:** Existing backend API, service, repository, and audit patterns.
- **How:** Validate the entire submitted update before mutation, retain version/source references, and write an audit event for approval.
- **Done when:** Each action has a persisted result and approval is attributable to the provider and summary version.

### Step 3: Build the draft review panel

- **What to do:** Display the draft with source support and uncertainty indicators and provide the supported review actions.
- **Where:** `frontend/`, following existing client detail and form patterns.
- **How:** Keep the editable draft separate from source material, clearly label status, and require a deliberate approval action.
- **Done when:** The provider can edit, save, reject, regenerate, or approve and sees the resulting status.

### Step 4: Verify approval and audit behavior

- **What to do:** Add focused tests for review actions, state transitions, provider scope, and audit recording.
- **Where:** Existing backend and frontend test locations.
- **How:** Verify failed or rejected operations do not accidentally persist as approved.
- **Done when:** Tests prove the approved version is saved and an audit event is recorded only for successful approval.

## Interface and Data Contracts

- All review operations are authenticated and provider-scoped.
- Approval is an explicit action and is associated with the approved summary version.
- Save-draft, reject, and approve are distinguishable persisted states.
- Successful approval produces an audit event; failed approval does not.

## Verification

1. Run `cd backend && pytest`.
2. Run `cd frontend && npm run build`.
3. Review a generated draft, edit and save it, then reject and approve drafts in separate checks.
4. Confirm that approved content is persisted, visible in the client detail workflow, and represented in the audit history.

## Acceptance Criteria

- [x] Provider can view and edit a generated draft.
- [x] Provider can save a draft, regenerate it, reject it, or explicitly approve it.
- [x] Status transitions are validated by the backend and scoped to the provider.
- [x] Successful approval saves the approved version and records an audit event.
- [x] Review content rejects blank or oversized text and drafts without statements.
- [x] Regeneration checks status and version before calling the summary generator.
- [x] Editing a statement removes its old citations and marks it as an inference.

## Out of Scope

- Client-facing access or delivery of summaries.
- Automatic approval or approval by a model.
- Generating tasks, action plans, or appointment changes.

## Notes

Approval must remain a provider-controlled checkpoint. Preserve prior versions or sufficient version history so the approved content can be distinguished from an earlier draft.

The summary persistence contract required by this workflow is implemented here in coordination with phase3-feature5: summaries retain immutable content versions, and approval events point to the exact version approved by the provider.

## Verification Results

- `backend/.venv/bin/python -m pytest`: 86 passed (one existing Starlette/httpx deprecation warning).
- `frontend/npm run build`: passed (one existing Next.js middleware-convention deprecation warning).
- The `0006_summary_review_approval` migration upgraded a disposable SQLite database successfully.
- Pylance diagnostics for changed application files: no errors.
- `git diff --check`: passed.
- Deterministic service and API tests cover edit/version history, regenerate-after-reject, provider scope, source citation validation, stale writes, invalid transitions, approved-version retrieval, and provider-attributed approval audit records. Additional tests verify content constraints and confirm invalid regeneration requests do not invoke the generator.
- Final review after the follow-up fixes: **Ready to complete**.
