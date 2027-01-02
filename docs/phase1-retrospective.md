# Phase 1 Retrospective (Days 1-25)

Written by Fayza (Backend & AI Lead), 2027-01-01. Honest version: what shipped, what broke, what is still open.

## 1. Where we are

Phase 1 backend is built, tested and running on staging.

- Staging API: https://selamforge-api-fayza.azurewebsites.net (`/health`, `/docs` both 200).
- Test suite: 81 passing at the end of Day 24 (run locally against a dev Postgres, and in CI on every PR).
- Deploys: GitHub Actions "Deploy Backend to Azure" on every merge to `main`.

## 2. What shipped

| Area | State |
|---|---|
| Auth + multi-tenancy | JWT with `org_id`, `sub`, `role`. Every tenant table filtered by org. RBAC via `require_role`. |
| Org units + employees | CRUD, cycle protection, cannot delete a unit that still has employees (409). |
| CSV import | Valid rows are saved; invalid rows are reported with row, field and message (mixed-CSV test: 2 created, 4 errors). |
| Leave | Balance per employee, nightly proportional accrual job (APScheduler). |
| Attendance | Clock-in/out, double clock-in rejected (409), geofence with haversine (422 beyond the allowed radius, default 150 m). |
| Event outbox | `emit_event` + worker. `employee.created` creates a leave balance. Exponential backoff (2s, 4s, 8s ... max 5 min), savepoint per handler. |
| AI infrastructure | Azure OpenAI: `text-embedding-3-small` (1536 dims) and a chat deployment (`gpt-4.1-mini`). pgvector enabled on staging. Fallback chain for chat providers. |
| Copilot | `POST /api/v1/copilot/query` echo stub so the frontend can build against the final contract. |
| Staging | Azure App Service (B1, Linux, Python 3.11), Postgres Flexible Server with pgvector, Azure OpenAI. |

## 3. What went well

- Tenant isolation held up under test: cross-org reads return 404, cross-org writes are refused, in both directions (every tenancy test runs as A-attacks-B and B-attacks-A).
- The event outbox design was right: failures are recorded, events without a handler wait instead of being dropped.
- Small PRs with CI meant `main` could be repaired quickly when it broke.
- The whole staging environment was rebuilt from migrations + seed in one sitting after the old subscription was disabled. That proves the setup is reproducible.

## 4. What went wrong (honest findings)

### Bugs found and fixed
1. **`main` CI was red** because of a test bug (`test_org_unit_parent_can_be_cleared_and_cycles_are_rejected` cleared the parent before checking the cycle). The API was right, the test was wrong. Fixed in PR #33.
2. **Dangling tokens were accepted.** A correctly signed token for a user that does not exist (deleted user, unknown org, or org/user mixed from two orgs) passed authentication. Fixed on Day 24: non-UUID claims are rejected, and the user must exist in that org (401 otherwise).
3. **Event worker starvation.** The worker took the oldest 10 pending events and then skipped those without a handler. Events with no handler (e.g. `attendance.clock_out`, waiting for Day 75) would eventually fill every batch and block all other events. Fixed: the worker only selects event types that have a handler.
4. **Event worker committed after every event**, releasing the row locks of the rest of the batch (double-processing risk with more than one worker). A failing handler could also leave the session half-written. Fixed: one savepoint per handler, one commit per batch.
5. **No retry delay.** A failing event was retried on every 5-second poll until it hit max attempts. Fixed with exponential backoff (`events.next_attempt_at`).

### Process problems
- **Two PRs (#35, #36) were merged without review** because Selam was sick. Agreed as a one-time exception. She should read both when she is back.
- **Secrets were pasted into chat several times** (database password twice, the Neon dev password, an earlier `SECRET_KEY`). The staging DB password was rotated. Still open: confirm the Neon password was reset and rotate `SECRET_KEY`.
- **Deploys do not run migrations.** Every schema change needs a manual `alembic upgrade head` against Azure before the merge. It is easy to forget, and a forgotten migration means a broken deploy.
- **Two merges in a row caused a failed deploy** (deploys collided). A re-run fixed it. Merge one, wait for green, then merge the next.
- **The Day 16 demo outcome and feedback were never written down.**
- **The full test suite takes about 7 minutes** (remote dev database, slow fixtures). People will skip it unless this is fixed.

## 5. Known gaps and backlog

Priority: H = before Phase 2 work depends on it, M = soon, L = cleanup.

| # | Item | Priority |
|---|---|---|
| 1 | No admin API to set org-unit `latitude`, `longitude`, `allowed_radius_meters` (staging coordinates were set with SQL). Geofencing is unusable from the UI. | H |
| 2 | Add migrations to the deploy workflow (or a documented pre-merge checklist step). | H |
| 3 | Rotate `SECRET_KEY`; confirm Neon password reset. | H |
| 4 | The token check now costs one extra DB query per request. Fine at this scale; cache or fold into the existing session later. | M |
| 5 | Raw SQL or vector similarity queries bypass the ORM tenant filter. Any pgvector query must filter by `org_id` explicitly and have a cross-org test. | H |
| 6 | Speed up the test suite (shared fixtures, local Postgres in Docker). | M |
| 7 | Record the Day 16 demo feedback. | M |
| 8 | Frontend dashboard still shows hardcoded numbers (New hires, Open positions, Attendance rate). | M |
| 9 | Check cost of the old unrelated resource group `fayz_journay(AI)` on the student subscription; delete only if confirmed unused. | M |
| 10 | `datetime.utcnow()` deprecation, `@app.on_event("startup")` deprecation, Pydantic class-based `Config` deprecation, Node 20 deprecation in GitHub Actions. | L |

## 6. Cross-check: Talent Acquisition schema vs Day 22/23 AI infrastructure

**Status: to be completed against the Phases 2-7 guide.** Questions to answer when the schema plan is open:

- Do resume / candidate embeddings use `text-embedding-3-small` (1536 dimensions)? The vector column size must match.
- Are candidate and job tables `TenantScopedModel` (org_id on every row)?
- Every similarity search must filter by `org_id` in the query itself and have a cross-org test (see backlog item 5).
- Does the copilot contract (`{"query": str}` in, `{"answer": str}` out) need sources/citations for candidate matching? Decide before Selam builds the UI.
- Embedding calls cost money and can fail: are they done in an event handler (with the new backoff) instead of inside the request?

## 7. API shapes to confirm with Selam

Current routes under `/api/v1`: `auth/register`, `auth/login`, `org-units`, `employees` (+ CSV import), leave balance, attendance clock-in/out, `copilot/query`, `_debug/whoami` (debug only, remove before production).

To agree with Selam:
- The error format the frontend should expect (401 `invalid or expired token`, 403 `insufficient permissions`, 404 for cross-org, 409, 422).
- The copilot request/response contract, and whether it will stream.
- Which Phase 2 endpoints she needs first.
- New backend URL for Vercel: `NEXT_PUBLIC_API_URL=https://selamforge-api-fayza.azurewebsites.net`.

## 8. Risks going into Phase 2

1. Migrations are manual, so a forgotten one takes staging down.
2. Student-subscription credit is limited; the last subscription ran out. Watch cost weekly.
3. Only one reviewer exists. When she is away, work is merged unreviewed.
4. Azure OpenAI quota is tight (some models had zero quota). Keep the chat deployment name configurable.

## 9. Day 25 checklist

- [x] Retrospective written (this document)
- [ ] Talent Acquisition schema cross-check (needs the Phases 2-7 guide)
- [ ] API shapes confirmed with Selam
- [ ] Selam reviews PRs #35 and #36
