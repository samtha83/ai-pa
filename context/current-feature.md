# Current Feature

## Status

Complete

## Goals

<!-- Goals & requirements -->

## Notes

<!-- Any extra notes -->

## History

- Completed: Backend Summary Orchestration
  - Started from `context/features/phase3-feature6-summary-orchestration.md`.
  - Added LangGraph orchestration for summary draft generation, persistence, provider approval checkpoints, and explicit approval/rejection resume paths.
  - Added SQLite-backed checkpoint persistence and a durable summary-workflow registry with provider isolation.
  - Added migration `0007_summary_workflow_checkpoints`, workflow/API regression coverage, invalid-decision and repeated-resume checks, and cross-provider denial.
  - Focused summary/repository tests: 19 passed.
  - Full backend suite: 90 passed.
  - Migration upgrade/downgrade/upgrade round trip and `git diff --check` passed.
- Completed: Client Model
  - Started from `context/features/phase2-feature3-client-model.md`.
  - Added provider-owned client persistence, an Alembic migration, payload schemas, provider-scoped repository/service methods, and authenticated list/create/detail/update routes.
  - Verified migration and persistence behavior, invalid payload rejection (including explicit null status on update), and cross-provider denial; full backend suite passes with 27 tests.
- In Progress: Provider Profile Model
  - Started on branch `feature-provider-profile-model`.
  - Confirmed the Phase 1 provider model and initial migration already exist; implementation will build on them rather than duplicate the table.
- Completed: Provider Profile Model
  - Added provider profile metadata through an additive Alembic migration and extended the existing SQLAlchemy model.
  - Added timezone-aware Pydantic validation, provider-ID-scoped repository/service access, and persistence tests.
  - Migrated the local SQLite database to `0002_provider_profile` and verified all 9 backend tests pass.
  - Left API routes and frontend screens to their dedicated Phase 2 features.
- Completed: Create Repo Structure
  - Added dedicated `frontend/`, `backend/`, and `data/` runtime directories.
  - Added a tracked `.env.example` template for safe local configuration.
  - Updated `.gitignore` to protect secrets, SQLite files, generated output, and local caches.
  - Kept documentation in `docs/` for later feature work.
- Completed: Initialize Frontend Stack
  - Created the Next.js App Router frontend in `frontend/`.
  - Enabled TypeScript, Tailwind CSS, and the local app shell.
  - Added placeholder routes for login, dashboard, clients, calendar, and settings.
  - Added loading, error, and not-found states plus a typed API client boundary.
  - Verified the app compiles successfully with `npm run build`.
- Completed: Initialize Backend Stack
  - Added the FastAPI app package with typed settings and application wiring.
  - Created the versioned `/api/v1` route structure and health endpoint.
  - Added correlation IDs, local CORS middleware, and structured JSON error responses.
  - Verified behavior with pytest: 2 backend API tests passed.
- Completed: Add SQLite Layer
  - Added configurable SQLAlchemy sessions and Alembic migrations for local SQLite.
  - Added provider and demo-session foundation tables with timestamps, foreign keys, indexes, and revocation state.
  - Added database readiness reporting and isolated migration tests.
  - Verified the backend suite with 5 passing tests.
- Completed: Add Demo Auth
  - Added idempotent demo-provider seeding and server-validated cookie sessions.
  - Added login, logout, current-user, and protected backend auth routes.
  - Connected frontend login, logout, session state, and protected-route redirects.
  - Verified the backend suite with 7 passing tests and the frontend production build.
- Completed: Add Startup Docs
  - Added clean-checkout setup, environment, startup, migration, testing, and reset instructions.
  - Documented SQLite provider records and the current demo-auth limitation.
  - Verified migrations, provider lookup, backend tests, frontend build, and documentation formatting.
- Completed: Provider Preferences Model
  - Added provider-scoped preferences with defaults, validation, migration, and authenticated read/update routes.
  - Enforced offset-free local working-hour values; verified 7 focused and 15 total backend tests.
- Completed: Client Model
  - Added provider-scoped client persistence, validation, migration, and authenticated CRUD endpoints; verified with 27 passing backend tests.
- Completed: UI Screens
  - Added provider settings and provider-scoped client create, list, detail, and edit screens with explicit loading, error, and empty states.
  - Added authenticated provider profile read/update endpoints and fixed app-shell session hydration and profile-name refresh behavior.
  - Verified the frontend production build, all 29 backend tests, and local browser flows for settings and client persistence after refresh.
- Completed: UI Screens
  - Merged provider settings and provider-scoped client list, create, detail, and edit screens into `main`.
  - Added authenticated provider profile endpoints and verified the production build, 29 backend tests, and browser persistence flows.
- Completed: API Routes
  - Verified authenticated, provider-scoped profile, preferences, and client endpoints were already registered and wired to their scoped services.
  - Added regression tests for unauthenticated profile/client requests, rejection or ignoring of request-supplied provider IDs, and denial of cross-provider client updates.
  - Verified all 31 backend tests pass.
- Completed: API Routes
  - Confirmed the existing provider profile, preferences, and client routes are authenticated and provider-scoped.
  - Added tests for session-only provider scope, auth requirements, validation errors, and cross-provider client update denial.
  - Verified 31 backend tests pass; merged the regression coverage into `main`.
- In Progress: Repository Layer
  - Started from `context/features/phase2-feature6-repository-layer.md` on branch `feature-repository-layer`.
  - Confirmed provider, preferences, and client repositories are already wired through their services; adding direct tests for persistence and provider scoping.
- Completed: Repository Layer
  - Added direct repository tests for provider, preference, and client persistence, defaults, and provider scoping.
  - Validated every update field before mutation to prevent partial session changes when an unsupported field is supplied.
  - Added an internal provider repository create operation without adding a profile creation API or UI.
  - Verified 7 repository tests and all 38 backend tests pass.
- Completed: Session Input Model
  - Added the provider-scoped session input model, migration, and repository operations for raw text and transcript file references, including processing status and source metadata.
  - Enforced client/provider ownership with a composite database foreign key and enabled SQLite foreign-key enforcement on application connections.
  - Added persistence, validation, migration, isolation, and database-constraint regression tests; all 48 backend tests pass.
- Completed: Notes Upload and Capture Flow
  - Added authenticated provider-scoped text and local transcript upload/list endpoints with backend file type and size validation.
  - Added transcript capture tabs and saved-input status states to the client detail workflow.
  - Added API coverage for text, accepted transcript files, invalid input, provider isolation, and authentication.
  - Verified all 55 backend tests pass and the frontend production build succeeds.
- Completed: Notes Capture Review Follow-Up
  - Added an ASGI upload-limit middleware for transcript routes, configured JSON 413 responses, and retained endpoint-level defense.
  - Changed persisted transcript references to provider/client-scoped storage keys that resolve under the configured upload directory.
  - Added `python-multipart` to the regenerated uv lockfile and added storage, persistence-failure, and ingestion-limit tests.
  - Verified the lockfile, frontend build, 23 focused session-input tests, and all 61 backend tests.
- Completed: Summary Review and Approval Workflow
  - Added provider-scoped persisted summaries, immutable versions, legal draft/rejected/approved transitions, and approval audit records linked to the exact approved version.
  - Added authenticated API operations for saving, editing, regenerating, rejecting, approving, listing, and retrieving summary versions; source citations are revalidated against the saved input.
  - Added client-detail review controls for editing, saving, regenerating, rejecting, and explicitly approving summaries, with persisted summaries available after refresh.
  - Hardened review validation against blank/oversized content and empty drafts; regeneration now checks status/version before calling the model, and edited statements lose stale citations and are marked as inferences.
  - Verified the migration, all 86 backend tests, the focused review tests (8 passed), the frontend production build, and changed-file diagnostics.
- Completed: Summary Persistence Layer
  - Added provider-scoped approved-summary version retrieval to the summary repository and routed summary review reads through it.
  - Added direct cross-provider denial coverage for approved-version lookup; retained immutable version and approval audit behavior.
  - Verified migration upgrade/downgrade/upgrade round trip, 9 focused summary/migration tests, and all 86 backend tests.
