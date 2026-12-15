# Feature: Notes Upload and Capture Flow

- **Phase:** Phase 3: Session Summary Workflow
- **Feature ID:** phase3-feature2
- **Status:** Completed
- **Source plan:** docs/mvp-build-plan.md

## Goal

Let a provider capture session notes as text or upload a transcript file, save the input against a provider-owned client, and see its processing status.

## Non-Goals

- Generating or approving a session summary.
- Automatically transcribing audio or video.
- Sending uploaded content to external storage or services.

## Why This Matters

Providers need a simple, traceable way to supply source material before the summary workflow can begin. Showing the saved input and its status makes the process understandable and recoverable.

## Prerequisites

- Phase 2 client management and authenticated provider scope are available.
- `phase3-feature1-session-input-model.md` is complete, including persistence and provider-scoped access.

## Technical Solution

Add a provider-authenticated capture flow that accepts either text notes or a transcript file and saves a session input record using the Phase 3 model. Follow the existing frontend form, API client, route, validation, and error-state patterns. Validate file type and size on the server according to the repository's existing configuration conventions; do not trust client-only checks. Keep uploaded content local for this MVP and never expose a provider-agnostic upload path.

## Implementation Steps

### Step 1: Add authenticated session-input API operations

- **What to do:** Provide the API contract for creating a text input or transcript file reference and retrieving the provider's inputs for the selected client.
- **Where:** `backend/app/api/` and the existing backend service/repository layers.
- **How:** Derive provider identity from the authenticated session, validate that the client is in scope, validate the input form, and return explicit validation and lookup errors.
- **Done when:** API tests prove valid inputs are saved and cross-provider client IDs are rejected.

### Step 2: Build the text and transcript capture interface

- **What to do:** Add a client-scoped form for entering notes or selecting a transcript file.
- **Where:** `frontend/`, following the existing client detail and form patterns.
- **How:** Keep text and file submission modes clear, show required-field and upload errors, and disable duplicate submissions while saving.
- **Done when:** A provider can submit either supported input form from the client workflow.

### Step 3: Show saved input status

- **What to do:** Display saved session inputs and their processing status in the relevant client workflow.
- **Where:** `frontend/`.
- **How:** Render loading, empty, success, and error states using the existing UI conventions; refresh or update the list after a successful save.
- **Done when:** A newly saved input is visible with its current status after submission and after reloading the client view.

### Step 4: Verify the capture flow

- **What to do:** Add focused backend and frontend coverage for capture, validation, and status display.
- **Where:** Existing backend and frontend test locations.
- **How:** Cover text input, an accepted transcript file, invalid input, upload failure, and provider-scope rejection.
- **Done when:** Automated checks demonstrate the supported capture paths and their failure states.

## Interface and Data Contracts

- Create requests identify a client and provide either raw text or a transcript file, not an ambiguous combination.
- Provider identity comes from the authenticated session, not request payload.
- Responses include the saved input identity, input type, creation time, and processing status.
- File type and size are validated by the backend; uploaded data remains local in this MVP.

## Verification

1. Run `cd backend && pytest`.
2. Run `cd frontend && npm run build`.
3. Manually enter text and upload a supported transcript for a provider-owned client; confirm saved status is visible after refresh.
4. Confirm invalid uploads and out-of-scope client IDs show explicit errors and do not create records.

## Acceptance Criteria

- [x] Provider can save text notes for a provider-owned client.
- [x] Provider can upload a transcript file subject to backend validation.
- [x] Saved inputs are provider-scoped and their status is visible in the UI.
- [x] Loading, empty, success, and failure states are clear to the provider.

## Out of Scope

- Audio/video transcription.
- Summary drafting, review, and approval.
- External file storage or integrations.

## Notes

Treat transcript content as sensitive client material. Avoid logging raw text or file contents, and show explicit errors without exposing server paths or internal details.
