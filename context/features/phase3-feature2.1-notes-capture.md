# Feature: Notes Capture Review Follow-Up

- **Phase:** Phase 3: Session Summary Workflow
- **Feature ID:** phase3-feature2.1
- **Status:** Completed
- **Source plan:** docs/mvp-build-plan.md
- **Follow-up to:** `context/features/phase3-feature2-notes-capture.md`

## Goal

Harden the implemented notes and transcript capture flow so upload size limits are enforced during request ingestion, persisted file references remain consistent with configurable local storage locations, the dependency lock is reproducible, and storage failures are covered and cleaned up safely.

## Non-Goals

- Adding audio or video transcription.
- Generating or approving session summaries.
- Moving uploads to external or provider-agnostic storage.
- Changing the existing session-input model or processing-status states.

## Why This Matters

The original capture feature is implemented, but review found resource-boundary, configuration-consistency, dependency reproducibility, and failure-cleanup gaps. Resolving them prevents oversized or malformed multipart requests from causing avoidable resource use, avoids broken transcript references when storage settings change, and protects against orphaned local files or failed persistence records.

## Prerequisites

- `phase3-feature2-notes-capture.md` remains the baseline requirements reference.
- The provider-scoped session-input model and API routes are present.
- `python-multipart` is declared as a backend dependency.
- The existing upload configuration uses `TRANSCRIPT_UPLOAD_DIR`, `MAX_TRANSCRIPT_UPLOAD_BYTES`, and `ALLOWED_TRANSCRIPT_EXTENSIONS`.

## Technical Solution

Add framework or middleware-level protection for multipart transcript request size in addition to the existing post-parsing byte check. Keep the 10 MB application limit as a clear default, and distinguish the maximum transcript file size from multipart envelope bytes. Enforce both a bounded ingestion total and the actual file-size limit before or while the request body is ingested, rather than rejecting valid files based only on the multipart body size.

Build the transcript route pattern from the configured `API_PREFIX` instead of hard-coding `/api/v1/`, so ingestion protection follows custom API prefix configuration.

Make configured transcript storage the source of truth for file references. Persist a reference that resolves to the actual file written under `TRANSCRIPT_UPLOAD_DIR`, without exposing server paths or provider-agnostic upload paths to API consumers or logs.

Update the backend lockfile to include `python-multipart` and its resolved transitive dependencies. Add focused tests that cover write and persistence failures, verify cleanup of partially written files, and confirm no session-input record remains after a failed save.

## Implementation Steps

### Step 1: Bound transcript request ingestion

- **What to do:** Enforce a hard request or multipart body-size boundary as close to request ingestion as the repository framework supports.
- **Where:** `backend/app/`, especially `backend/app/api/v1/session_inputs.py` and application middleware or configuration.
- **How:** Use `MAX_TRANSCRIPT_UPLOAD_BYTES` as the actual maximum transcript file size. Add a bounded multipart-envelope allowance for boundaries and form metadata, or parse multipart boundaries safely so valid files at or below the limit are not rejected. Build the matched transcript route from `settings.API_PREFIX` rather than hard-coding `/api/v1/`. Retain the read-loop file-size check as defense in depth and avoid buffering or storing oversized content.
- **Done when:** Oversized transcript files are rejected with an explicit 413 response before multipart parsing or storage use, valid files up to the configured limit remain accepted, and custom `API_PREFIX` values receive the same protection.

### Step 2: Align persisted references with configured storage

- **Where:** `backend/app/services/session_input.py` and `backend/app/core/config.py`.
- **How:** Derive the persisted `file_reference` from the actual resolved write location or from a provider/client-scoped relative reference that can be resolved safely by the configured storage layer. Remove the hard-coded `data/uploads/transcripts` reference. Do not return absolute server paths or raw internal file paths in API responses.
- **Done when:** Overriding `TRANSCRIPT_UPLOAD_DIR` in configuration does not create a persisted reference that differs from the actual file location.

### Step 3: Reproduce the multipart dependency in the lockfile

- **Where:** `backend/pyproject.toml` and the backend lockfile.
- **How:** Regenerate or update the lockfile using the repository's package-manager convention, ensuring `python-multipart` is resolvable in clean or locked environments.
- **Done when:** A clean locked environment can install dependencies and register the upload route without a missing `python-multipart` import error.

### Step 4: Add storage and persistence failure coverage

- **Where:** `backend/tests/test_session_inputs_api.py` and focused service tests where appropriate.
- **How:** Force a local write failure or repository persistence failure. Assert an explicit API error is returned, no session-input record is created, and no partial or orphaned transcript file remains.
- **Done when:** Upload-failure tests prove both API behavior and cleanup invariants.

### Step 5: Re-run focused and complete verification

- **What to do:** Run backend tests and the frontend build; repeat invalid and cross-provider upload checks.
- **Where:** Repository root.
- **How:** Run `cd backend && pytest` and `cd frontend && npm run build`, plus any repository-supported lock/environment verification command.
- **Done when:** The full backend suite passes, the frontend build passes, oversized uploads return 413, configured storage references are consistent, and failure tests pass.

## Interface and Data Contracts

- File references remain opaque local references stored against the provider-owned client.
- Provider identity continues to come from the authenticated session, never from a request payload.
- Oversized transcript uploads return an explicit size error; invalid file types and empty files remain validation errors.
- API responses continue to include saved input identity, input type, creation time, and processing status.
- Internal storage paths, absolute filesystem paths, and server details must not be returned or logged.

## Verification

1. Run `cd backend && pytest`.
2. Run `cd frontend && npm run build`.
3. Verify a clean dependency installation or lockfile resolution includes `python-multipart`.
4. Upload a supported file below the size limit and confirm it is saved and listed.
5. Upload an oversized transcript and confirm it is rejected with an explicit 413 error before normal endpoint reads.
6. Upload a valid transcript near the configured size limit and confirm multipart envelope bytes do not cause a false rejection.
7. Configure a custom `API_PREFIX` and confirm the transcript ingestion limit applies to that route.
8. Override `TRANSCRIPT_UPLOAD_DIR` and confirm the physical file and persisted reference resolve consistently.
9. Force a storage or persistence failure and confirm no orphaned file or input record remains.

## Acceptance Criteria

- [x] Multipart uploads enforce the transcript file-size limit during request ingestion without rejecting valid files near the limit, and support custom `API_PREFIX` route configuration.
- [x] Persisted file references match the actual configured local upload location.
- [x] The backend lockfile includes the multipart parser dependency and supports clean locked installation.
- [x] Upload write and persistence failures return explicit errors without leaving orphaned files or records.
- [x] Existing text capture, valid transcript capture, provider isolation, and status display remain preserved.

## Out of Scope

- External object storage or signed URLs.
- Request-content scanning or malware classification.
- Audio/video file support or transcription.
- Summary generation and approval.
- Changes to processing status semantics.

## Notes

Treat transcript content as sensitive client material. Never log raw text or file contents. Preserve provider/client scoping for every storage and persistence operation, and ensure all cleanup occurs for provider-owned clients only.

## Review Findings to Address

- [x] Correct middleware size accounting so `MAX_TRANSCRIPT_UPLOAD_BYTES` limits the transcript file, not the complete multipart envelope, without false rejections near the limit.
- [x] Construct the protected transcript route from `API_PREFIX` so middleware behavior remains correct under custom API prefix configuration.
