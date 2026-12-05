## Write Obsidian notes only when they change (ga-az2c)

**Problem.** The installed `aegis-obsidian-reconcile` service rewrote every vault note on every run, even when nothing had changed. On 2026-12-05, all 4,831 notes under `GasCity/hpfetcher/Aegis` were rewritten within 45 minutes while the project was idle. That's about 15,000 needless writes per run, and Obsidian and any vault sync reprocess every one.

**Change.**
- The project-vault and continuity-dashboard publishers keep an existing note when its bytes, file type, owner, group, mode and link count (exactly 1) already match what a fresh publication would produce. They take the group from a setgid parent or the effective GID, and the mode from file creation or the continuity 0644 policy.
- Any other note is staged fresh, as before.
- When `os.link` fails (ENOTSUP, EXDEV and the like), the publishers fall back to a fresh copy.
- Atomic publication, rollback, symlink and ownership checks, and read-error refusal are unchanged.
- Installer rollback is unchanged from main. Its only change is that the installed runtime archive (`RUNTIME_MODULES`) now ships the new shared helper `aegis_foundation/obsidian_file_reuse.py`.
- No freshness or health check depends on note mtimes. Health uses `last_success.completed_at`.

**Review.** Codex built it. Three fix rounds, and the final delta reviews PASS from both independent reviewers. The first version reused hard links without checking mode, group or link count. Its rollback reuse was later removed after two rounds of regressions.

**Tests.** All seven `tests/claude_adapter/test_obsidian*.py` modules pass: 146 passed on the host. The run is recorded in the archived work-tracking reports. The regressions cover:
- unchanged inode and mtime in mixed publications;
- hard-link failure fallback;
- mode and GID drift;
- outside aliases with `st_nlink > 1`;
- deleted-note repair and read-error refusal;
- runtime archive inclusion.

**Work tracking.** The bead's work-tracking context is archived in this PR, so `main` keeps no ACTIVE folder.
