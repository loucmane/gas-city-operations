## Accept the bd write counter `revision` as a native write delta (ga-7pp6)

The live bd fork bumps a top-level `revision` field on every bead write. The workflow runtime compares a bead before and after its own write, and accepted only `updated_at` and `started_at` as native changes. Every `workflow.py begin` therefore refused with "unexpected ownership write delta". This was first seen on 2026-12-05 with ga-az2c, the first begin since the bd fork went live. Dispatch's route check and the coordinate and attachment checks had the same gap.

**Change.** `revision` is treated like `updated_at` in the four after-write comparisons:
- `workflow_ownership._verify_delta`, via the new `NATIVE_WRITE_FIELDS`;
- `workflow_coordinate._semantic`;
- `workflow_attachment_reconcile._body`;
- `workflow_dispatch.CLAIM_FIELDS`, where `revision` may change but never disappear.

`workflow_dispatch.untouched`, a no-write check, deliberately still treats a revision bump as a change.

**Tests.** The new `tests/meta_workflow_guard/test_workflow_native_revision.py` uses a fake store that bumps `revision` on every write. Covered:
- begin, then note, create and depend, each applied and replayed;
- a real extra delta is still refused;
- dispatch's route delta accepts a revision bump but refuses a removed one;
- `untouched` still sees the bump.

All five tests were red before the change, with begin failing on the same live error. The host results:
- workflow ownership, coordinate, dispatch, attachment and transition modules plus the new module: 154 passed (188 with the transitions module);
- stationary dispatch, orchestrator and runtime: 284 passed.

**Process.** Coordinator-fix exception approved by the operator on 2026-12-05. Two independent reviews. The merge needs the operator's go.
