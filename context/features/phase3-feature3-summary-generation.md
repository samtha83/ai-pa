# Feature: Summary Generation Flow

- **Phase:** Phase 3: Session Summary Workflow
- **Feature ID:** phase3-feature3
- **Status:** Completed
- **Source plan:** docs/mvp-build-plan.md

## Goal

Generate a structured, reviewable session-summary draft from a saved session input using the provider's selected template, with source support and uncertainty clearly identified.

## Non-Goals

- Automatically approving or publishing generated content.
- Creating an action plan from the summary.
- Treating model-generated inference as verified fact.

## Why This Matters

A consistent draft helps providers turn rough session material into useful records while retaining the distinctions between supported facts, interpretation, and information that is missing or uncertain.

## Prerequisites

- `phase3-feature1-session-input-model.md` is complete.
- `phase3-feature2-notes-capture.md` is complete.
- Phase 2 provider preferences expose the selected summary template.

## Technical Solution

Add a summary-generation service that accepts an in-scope saved session input and the provider's configured template, then produces a structured draft with source support markers and explicit uncertainty/missing-information labels. Use the OpenAI API through an injectable generator boundary. Keep generation separate from persistence and approval decisions. Validate source ownership and every returned source line before generation output is returned, preserve a reference to the input, and return errors explicitly when generation fails rather than producing a success-shaped empty draft.

## Implementation Steps

### Step 1: Define the structured draft contract

- **What to do:** Specify the summary sections and the representation for supported source material, inference, uncertainty, and missing information.
- **Where:** Backend schemas and the existing summary workflow modules.
- **How:** Use typed request/response models and make the distinction between source-supported statements and inference explicit.
- **Done when:** Valid and invalid draft structures can be checked without relying on UI interpretation.

### Step 2: Implement template-aware draft generation

- **What to do:** Generate a draft from an authorized session input and provider template.
- **Where:** Backend service/orchestration boundary for the summary workflow.
- **How:** Load the template from provider preferences, pass only the selected input to generation, and attach traceable source markers to the result.
- **Done when:** The service returns a structured draft linked to the input and applies the provider's template.

### Step 3: Handle uncertainty and generation failures

- **What to do:** Represent uncertainty and missing information explicitly and surface generation failures.
- **Where:** Summary generation service and its API boundary.
- **How:** Do not invent unsupported facts or silently substitute a default draft when generation fails.
- **Done when:** Tests demonstrate that missing source details are labeled and a generation error is returned as an error.

### Step 4: Verify the generation contract

- **What to do:** Add focused tests for template selection, source linkage, structure, uncertainty, and provider scope.
- **Where:** `backend/tests/`.
- **How:** Use deterministic test doubles for any model-backed generation boundary.
- **Done when:** Tests assert the exact output shape and ensure a provider cannot generate from another provider's input.

### Implemented API

- `POST /api/v1/session-inputs/{session_input_id}/summary-draft` generates an ephemeral draft for the authenticated provider. It does not persist, approve, or publish the result.
- OpenAI configuration is supplied through `OPENAI_API_KEY` and `OPENAI_MODEL` (defaults to `gpt-4o`); no Azure endpoint or deployment is required.
- The service reads only the selected saved input, limits source content to 100,000 characters by default, and validates cited line numbers against the original source before returning source excerpts.
- A missing OpenAI API key returns 503; source-read, size, and model-generation failures return explicit non-success responses.

### Implemented UI

- Provider Settings loads and saves the provider-scoped `summary_template` preference.
- Available formats are SOAP, DAP, Coaching recap, Standard, Detailed, and Concise.
- Each saved session input has a **Generate summary** action. The client page displays the returned draft, classification, source excerpts, uncertainty, and missing information. Draft generation does not change processing status or save an approved record.

## Interface and Data Contracts

- Generation is requested for a persisted, provider-owned session input.
- Output is a structured draft containing source support markers and uncertainty/missing-information labels.
- The provider's summary template is selected from provider-scoped preferences.
- Draft generation does not itself approve or publish a summary.

## Verification

1. Run `cd backend && pytest`.
2. Verify a saved input produces a structured draft using the owning provider's configured template.
3. Verify source markers and uncertainty/missing-information labels are included and cross-provider input is denied.

## Acceptance Criteria

- [x] Summary drafts follow the provider's selected template.
- [x] Drafts are traceable to their source input and include validated support markers.
- [x] Facts, inference, uncertainty, and missing information are represented separately.
- [x] Generation errors are explicit and do not create a misleading successful draft.
- [x] Provider can select and save a summary template in Settings, then generate and review a draft from a saved client input.
- [x] SOAP, DAP, and coaching recap layouts are defined, with unsupported/missing content left explicit rather than filled in.

## Out of Scope

- Editing or approving the draft in the UI.
- Persisting approved summary versions.
- Action plan generation or chat retrieval.

## Notes

Generation output is a draft for provider review, not an authoritative clinical or professional determination. Preserve the source material and make uncertainty visible. The selected session input is sent to the configured OpenAI model; use only with an account and data-handling settings approved for that data.

## Verification Results

- `backend/.venv/bin/pytest -q`: 75 passed (one existing Starlette/httpx deprecation warning).
- `frontend/npm run build`: passed.
- Pylance diagnostics for changed application files: no errors.
- `git diff --check`: passed.
- `git diff --check`: passed.
- OpenAI SDK request construction, structured output parsing, provider scope, transcript-file reading, source-citation validation, configured template selection, and explicit error responses are covered by deterministic tests. No live OpenAI request was made.
- Frontend build verifies the template settings selector and per-input generation/preview states compile.
