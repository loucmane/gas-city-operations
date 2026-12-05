## Close the ga-e0t1 source record

This PR archives the `20260903-ga-e0t1-orchestrator-bootstrap` work-tracking context. It moves `docs/ai/work-tracking/active/...-ACTIVE` to `docs/ai/work-tracking/archive/...-COMPLETED` through the transactional source closeout (`codex-task work-tracking archive`), and updates the session, plan and plan-sync records.

**Why.** The ACTIVE folder on `main` made `workflow.py begin` refuse every new Operations bead with "inherited workflow context conflicts with new work". The `ga-e0t1` goal itself was closed out on 2026-09-30, when all five steps were delivered and runbook PR 396 merged.

**Beads (operator-approved closeout, 2026-12-05):**
- `ga-e0t1` and all of its children are closed: `ga-e0t1.1`, `.2`, `.8`, `.13` and `.22`, plus the linked `ga-ecwh`, `ga-tmgr` and `ga-fjoi`.
- `ga-fc6p` stays open as hardening of the closeout script. This archive is safe because no Git repository or worktree is anchored in the folder: it is 34 MB with no `.git`, and no worktree points into it.

**Scope.** Documentation and work-tracking records only. No code changes.
