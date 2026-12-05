## Accept the bd write counter `revision` as a native write delta (ga-7pp6)

The live bd fork bumps a top-level `revision` field on every bead write. The workflow runtime compares a bead before and after its own write, and accepted only `updated_at` and `started_at` as native changes. Every `workflow.py begin` therefore refused with "unexpected ownership write delta". This was first seen on 2026-12-05 with ga-az2c, the first begin since the bd fork went live. Dispatch's route check and the coordinate and attachment checks had the same gap.

**Change.** `revision` is an opaque, equality-only token with deliberately partial write coverage (bd `internal/types/types.go`, the RowVersion comment). It changes on claim, close, unclaim and the generic update path, but not on edge writes such as `dep add`.

Only across the workflow's OWN row write may it change, and it must never appear or disappear:
- `workflow_ownership._verify_delta` (the ownership update) and `workflow_coordinate._semantic(..., written=True)` (the note update) compare through the new presence-preserving view `workflow_ownership.revision_presence`;
- `workflow_dispatch.routed` (the route update) accepts a changed `revision` through `CLAIM_FIELDS` and now refuses one that appears or vanishes;
- `workflow_context_recovery._verify_postimage` (the child's ownership update during `reconcile-context`) compares through `revision_presence` too.

Every comparison where no row write is expected keeps the exact revision, unchanged from main:
- coordination replay;
- `workflow_dispatch.untouched`;
- all of `workflow_attachment_reconcile`, which is unchanged because `dep add` leaves the token alone.

**Tests.** The new `tests/meta_workflow_guard/test_workflow_native_revision.py` uses a fake store that bumps `revision` on every write. Covered:
- begin, then note, create and depend, each applied and replayed;
- a real extra delta is still refused;
- replay still refuses a revision-only drift (a change-and-restore by another writer), for note and create;
- a revision that vanishes across the ownership write is refused;
- dispatch's route delta accepts a revision bump but refuses one that is removed or added;
- `untouched` still sees the bump.

A new test in `test_workflow_context_recovery.py` covers the child revision bump during `reconcile-context`.

The first five tests were red on the base, with begin failing on the same live error. The tests added in review rounds 1 to 3 were red on the earlier candidates (6dce77d6, 2ff61be3 and 79d51311). On the host, the workflow modules, the new module and the stationary dispatch, orchestrator and runtime modules give 516 passed.

`workflow_coordinate.py` was already at 401 lines on main; this change adds two.

**Process.** Coordinator-fix exception approved by the operator on 2026-12-05. Two independent reviews. The merge needs the operator's go.
