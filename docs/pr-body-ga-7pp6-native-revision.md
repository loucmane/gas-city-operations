## Accept the bd write counter `revision` as a native write delta (ga-7pp6)

The live bd fork bumps a top-level `revision` field on every bead write. The workflow runtime compares a bead before and after its own write, and accepted only `updated_at` and `started_at` as native changes. Every `workflow.py begin` therefore refused with "unexpected ownership write delta". This was first seen on 2026-12-05 with ga-az2c, the first begin since the bd fork went live. Dispatch's route check and the coordinate and attachment checks had the same gap.

**Change.** Only across the workflow's OWN write may `revision` change, and it must never appear or disappear. The new helper `workflow_ownership.revision_presence` replaces its value with a presence marker. It is used in the after-write comparisons:
- `workflow_ownership._verify_delta`;
- `workflow_coordinate._semantic(..., written=True)` for the note write;
- in `workflow_attachment_reconcile`, the primary bead, which received the blocks edge.

`workflow_dispatch.CLAIM_FIELDS` gains `revision`; its existing rule already forbids removal.

Comparisons where no workflow write is expected keep the exact revision, as before:
- coordination replay;
- the attachment blocker snapshots;
- `workflow_dispatch.untouched`.

bd documents `revision` as changing on claim, close, unclaim and the generic update path.

**Tests.** The new `tests/meta_workflow_guard/test_workflow_native_revision.py` uses a fake store that bumps `revision` on every write. Covered:
- begin, then note, create and depend, each applied and replayed;
- a real extra delta is still refused;
- replay still refuses a revision-only drift (a change-and-restore by another writer), for note and create;
- a revision that vanishes across the ownership write is refused;
- dispatch's route delta accepts a revision bump but refuses a removed one;
- `untouched` still sees the bump.

The first five tests were red on the base, with begin failing on the same live error. The two added in review round 1 were red on the first candidate, 6dce77d6. On the host, the workflow modules, the new module and the stationary dispatch, orchestrator and runtime modules give 475 passed.

`workflow_coordinate.py` was already at 401 lines on main; this change adds two.

**Process.** Coordinator-fix exception approved by the operator on 2026-12-05. Two independent reviews. The merge needs the operator's go.
