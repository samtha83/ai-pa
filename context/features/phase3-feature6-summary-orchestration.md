# Feature: Backend Summary Orchestration

- **Phase:** Phase 3: Session Summary Workflow
- **Feature ID:** phase3-feature6
- **Status:** Complete
- **Source plan:** docs/mvp-build-plan.md

## Goal

Orchestrate summary generation and provider review with a LangGraph workflow that pauses at an approval checkpoint and resumes correctly after provider approval or rejection.

## Non-Goals

- Allowing a model to approve or execute a write action.
- Building action-plan or scheduling graphs from later phases.
- Replacing deterministic API validation, authorization, or persistence logic with graph state.

## Why This Matters

The workflow needs to preserve its draft and source context while waiting for a provider decision. A resumable checkpoint supports an explicit human approval boundary without losing the state needed to complete or reject the summary.

## Prerequisites

- `phase3-feature1-session-input-model.md`, `phase3-feature3-summary-generation.md`, and `phase3-feature5-summary-persistence.md` are complete.
- `phase3-feature4-summary-review-approval.md` has defined the provider actions and transition contract.
- LangGraph is available in the backend environment and its project usage pattern is established.

## Technical Solution

Implement a narrowly scoped LangGraph summary workflow that validates and loads an authorized input, invokes summary drafting, persists the draft, and pauses for a provider decision. Resume only from a valid persisted checkpoint and explicit authenticated provider action. Approval and rejection must follow the existing summary status and audit contracts; the graph must not bypass provider scoping, backend validation, or explicit approval.

## Implementation Steps

### Step 1: Define typed graph state and nodes

- **What to do:** Represent the input reference, provider/client context, draft, summary identifier, and decision state needed by the workflow.
- **Where:** Backend summary workflow/orchestration modules.
- **How:** Keep graph state minimal and typed; load sensitive source content only when needed and do not log it.
- **Done when:** State can flow through input validation, generation, persistence, and decision handling.

### Step 2: Add draft generation and persistence nodes

- **What to do:** Wire the existing generation and persistence operations into the graph.
- **Where:** Backend orchestration layer, reusing the summary service and repository.
- **How:** Route errors explicitly and avoid duplicating domain validation inside nodes.
- **Done when:** A valid request creates a persisted draft linked to its input and then reaches the review checkpoint.

### Step 3: Add approval checkpoint and resume paths

- **What to do:** Pause for provider review and resume on explicit approval or rejection.
- **Where:** Backend graph and the authenticated review API/service boundary.
- **How:** Associate checkpoints with the correct provider and workflow instance; validate the decision and current summary status before continuing.
- **Done when:** Approval saves and audits the approved version, while rejection records the rejected state without marking it approved.

### Step 4: Verify pause, resume, and isolation

- **What to do:** Add tests for workflow completion up to the checkpoint, approval resume, rejection resume, invalid decisions, and provider isolation.
- **Where:** `backend/tests/`.
- **How:** Use deterministic generation and checkpoint test setup consistent with the project's LangGraph conventions.
- **Done when:** Tests show the workflow cannot proceed past the checkpoint without an explicit valid provider decision.

## Interface and Data Contracts

- Workflow start references a persisted session input and authenticated provider context.
- Checkpoint state is associated with the provider and the summary workflow instance.
- Resume requires an explicit valid provider approval or rejection.
- Approval persists an approved version and audit event; rejection cannot produce an approved status.
- Graph orchestration does not replace API authorization or domain validation.

## Verification

1. Run `cd backend && pytest`.
2. Start a summary workflow and verify it pauses after persisting a draft.
3. Resume once with approval and once with rejection; verify their distinct persisted outcomes.
4. Verify invalid decisions and cross-provider resume attempts are rejected.

## Acceptance Criteria

- [x] LangGraph orchestrates input validation, summary drafting, and draft persistence.
- [x] Workflow pauses at an explicit provider approval checkpoint.
- [x] Valid approval and rejection resume through distinct, persisted paths.
- [x] No summary is approved without an authenticated provider decision.

## Out of Scope

- Action-plan, chat, scheduling, or research workflows.
- Model-driven approval decisions.
- External integrations or production distributed checkpoint storage.

## Notes

The checkpoint is a workflow boundary, not an authorization mechanism. Continue to enforce provider scope and status rules in the backend service/API layer when resuming.
