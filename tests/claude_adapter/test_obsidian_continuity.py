from __future__ import annotations

import errno
import json
import os
from pathlib import Path
import stat
import subprocess

import pytest

from aegis_foundation import obsidian_continuity
from aegis_foundation.obsidian_registry import ContinuityDashboardConfig


def _config(tmp_path: Path) -> ContinuityDashboardConfig:
    return ContinuityDashboardConfig(
        python=Path("/usr/bin/python3"),
        entrypoint=tmp_path / "continuity.py",
        workflow_registry=tmp_path / "projects.json",
        signing_policies=tmp_path / "signing-policies.json",
        output_dir=tmp_path / "vault" / "Continuity",
        freshness_sla_seconds=180,
        capture_timeout_seconds=30,
        live_index=None,
    )


def _report(*, ok: bool = False) -> dict[str, object]:
    return {
        "schema": "gas-city-workflow.continuity-report.v1",
        "ok": ok,
        "snapshot_sha256": "a" * 64,
        "registry_sha256": "b" * 64,
        "summary": {
            "counts": {"current": 1, "next": 1, "blocked": 1},
            "finding_count": 1,
        },
        "work": {
            "current": [
                {
                    "id": "rig:gascity:ga-root",
                    "bead_id": "ga-root",
                    "title": "Continuity initiative",
                    "status": "open",
                }
            ],
            "next": [],
            "blocked": [
                {
                    "id": "rig:gascity:ga-child",
                    "bead_id": "ga-child",
                    "title": "Blocked child",
                    "status": "open",
                }
            ],
            "deferred": [],
            "legacy": [],
            "generated": [],
            "orphaned": [],
        },
        "next_actions": [
            {
                "id": "rig:gascity:ga-next",
                "bead_id": "ga-next",
                "title": "Next child",
            }
        ],
        "findings": [
            {
                "code": "obsidian-project-unregistered",
                "project_id": "blog",
                "identity": "blog",
                "severity": "error",
                "surface": "obsidian",
                "bead_id": None,
            }
        ],
        "projects": [],
    }


def test_capture_accepts_operationally_blocked_report_and_constructs_fixed_argv(
    tmp_path: Path,
) -> None:
    config = _config(tmp_path)
    state = tmp_path / "state"
    state.mkdir()
    calls: list[tuple[str, ...]] = []

    def runner(argv: tuple[str, ...], _timeout: int) -> subprocess.CompletedProcess[bytes]:
        calls.append(argv)
        output = Path(argv[argv.index("--output") + 1])
        if "snapshot" in argv:
            output.write_text("{}\n", encoding="utf-8")
            return subprocess.CompletedProcess(argv, 0, b"", b"")
        output.write_text(json.dumps(_report()) + "\n", encoding="utf-8")
        return subprocess.CompletedProcess(argv, 3, b"", b"")

    report = obsidian_continuity.capture_report(
        config,
        installed_registry=tmp_path / "obsidian.json",
        state_dir=state,
        runner=runner,
    )

    assert report["ok"] is False
    assert len(calls) == 2
    assert calls[0][2:5] == ("snapshot", "--offline-beads", "--registry")
    assert "--obsidian-registry" in calls[0]
    assert calls[0][calls[0].index("--obsidian-cycle-status") + 1] == "idle"
    assert calls[1][2:4] == ("audit", "--snapshot")


def test_dashboard_is_deterministic_isolated_and_idempotent(tmp_path: Path) -> None:
    output = tmp_path / "vault" / "Continuity"
    output.parent.mkdir(parents=True)
    unrelated = output.parent / "unrelated.md"
    unrelated.write_text("preserve\n", encoding="utf-8")

    first = obsidian_continuity.build_dashboard(_report(), output)
    before = {
        path: (path.read_bytes(), path.stat()) for path in output.iterdir() if path.is_file()
    }
    second = obsidian_continuity.build_dashboard(_report(), output)

    assert first["status"] == "built" and first["changed"] is True
    assert second["status"] == "current" and second["changed"] is False
    for path, (content, info) in before.items():
        assert path.read_bytes() == content
        assert (path.stat().st_ino, path.stat().st_mtime_ns) == (info.st_ino, info.st_mtime_ns)
    assert unrelated.read_text(encoding="utf-8") == "preserve\n"
    status = (output / "Status.md").read_text(encoding="utf-8")
    assert all(heading in status for heading in ("## Now", "## Next", "## Blocked", "## Drift"))
    assert obsidian_continuity.gate_dashboard(_report(), output)["ok"] is True

    updated = {**_report(), "registry_sha256": "c" * 64}
    third = obsidian_continuity.build_dashboard(updated, output)
    assert third["status"] == "built" and third["changed"] is True
    report_path = output / "report.json"
    assert report_path.stat().st_ino != before[report_path][1].st_ino
    assert obsidian_continuity.gate_dashboard(updated, output)["ok"] is True
    status_path = output / "Status.md"
    content, info = before[status_path]
    after = status_path.stat()
    assert status_path.read_bytes() == content
    assert (after.st_ino, after.st_mtime_ns) == (info.st_ino, info.st_mtime_ns)


def test_dashboard_recreates_a_missing_digest_proven_note(tmp_path: Path) -> None:
    output = tmp_path / "Continuity"
    report = _report()
    obsidian_continuity.build_dashboard(report, output)
    status = output / "Status.md"
    status.unlink()
    report_path = output / "report.json"
    before = report_path.stat()

    assert obsidian_continuity.gate_dashboard(report, output)["ok"] is False
    with pytest.raises(obsidian_continuity.DashboardError, match="inventory drift"):
        obsidian_continuity.build_dashboard(_report(ok=True), output)
    assert not status.exists()

    assert obsidian_continuity.build_dashboard(report, output)["changed"] is True
    assert status.read_bytes() == obsidian_continuity.render_status(report)
    assert obsidian_continuity.gate_dashboard(report, output)["ok"] is True
    after = report_path.stat()
    assert (after.st_ino, after.st_mtime_ns) == (before.st_ino, before.st_mtime_ns)


@pytest.mark.parametrize("error", [errno.ENOTSUP, errno.EXDEV])
def test_dashboard_hard_link_failure_still_publishes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: int
) -> None:
    output = tmp_path / "Continuity"
    report = _report()
    obsidian_continuity.build_dashboard(report, output)
    note = output / "Status.md"
    before = note.stat()
    updated = {**report, "registry_sha256": "c" * 64}

    calls: list[Path] = []

    def refuse_link(source: Path, _destination: Path, *, follow_symlinks: bool) -> None:
        assert not follow_symlinks
        calls.append(source)
        raise OSError(error, "simulated hard-link failure")

    monkeypatch.setattr(os, "link", refuse_link)
    assert obsidian_continuity.build_dashboard(updated, output)["changed"] is True
    assert calls == [note]
    assert note.stat().st_ino != before.st_ino
    assert stat.S_IMODE(note.stat().st_mode) == 0o644
    assert note.read_bytes() == obsidian_continuity.render_status(report)
    assert json.loads((output / "report.json").read_bytes()) == updated
    assert obsidian_continuity.gate_dashboard(updated, output)["ok"]


@pytest.mark.parametrize("metadata", ["mode", "outside-alias"])
def test_dashboard_restages_unchanged_note_with_drifted_metadata(
    tmp_path: Path, metadata: str
) -> None:
    output = tmp_path / "Continuity"
    report = _report()
    obsidian_continuity.build_dashboard(report, output)
    note = output / "Status.md"
    content = note.read_bytes()
    alias = tmp_path / "outside.md"
    if metadata == "mode":
        note.chmod(0o666)
    else:
        alias.hardlink_to(note)
        assert note.stat().st_nlink == 2
    before = note.stat()

    updated = {**report, "registry_sha256": "c" * 64}
    assert obsidian_continuity.build_dashboard(updated, output)["changed"] is True
    assert note.stat().st_ino != before.st_ino
    assert stat.S_IMODE(note.stat().st_mode) == 0o644
    assert note.read_bytes() == content
    if metadata == "outside-alias":
        assert alias.stat().st_ino == before.st_ino
        assert alias.stat().st_nlink == 1
        assert stat.S_IMODE(alias.stat().st_mode) == 0o644
        assert alias.read_bytes() == content


def test_dashboard_restages_unchanged_note_with_drifted_group(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = tmp_path / "Continuity"
    report = _report()
    obsidian_continuity.build_dashboard(report, output)
    note = output / "Status.md"
    before = note.stat()
    lstat = Path.lstat

    def drifted_group(path: Path) -> os.stat_result:
        info = lstat(path)
        if os.path.samestat(info, before):
            fields = list(info)
            fields[stat.ST_GID] = os.getegid() + 1
            return os.stat_result(fields)
        return info

    monkeypatch.setattr(Path, "lstat", drifted_group)
    updated = {**report, "registry_sha256": "c" * 64}
    assert obsidian_continuity.build_dashboard(updated, output)["changed"] is True
    assert note.stat().st_ino != before.st_ino
    assert note.stat().st_gid == os.getegid()
    assert note.read_bytes() == obsidian_continuity.render_status(report)


def test_dashboard_read_failure_preserves_previous_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = tmp_path / "Continuity"
    report = _report()
    obsidian_continuity.build_dashboard(report, output)
    note = output / "Status.md"
    before = note.stat()
    read_bytes = Path.read_bytes

    def refuse_read(path: Path) -> bytes:
        if path == note:
            raise PermissionError("simulated note read failure")
        return read_bytes(path)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_bytes", refuse_read)
        with pytest.raises(PermissionError, match="simulated note read failure"):
            obsidian_continuity.build_dashboard(_report(ok=True), output)

    after = note.stat()
    assert (after.st_ino, after.st_mtime_ns) == (before.st_ino, before.st_mtime_ns)
    assert obsidian_continuity.gate_dashboard(report, output)["ok"]
    assert list(tmp_path.iterdir()) == [output]


def test_dashboard_failed_publication_restores_previous_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = tmp_path / "Continuity"
    report = _report()
    obsidian_continuity.build_dashboard(report, output)
    before = {path: path.stat() for path in output.iterdir()}
    real_replace = os.replace
    moves: list[tuple[Path, Path]] = []

    def refuse_publication(source: Path, destination: Path) -> None:
        moves.append((source, destination))
        if len(moves) == 2:
            raise OSError("simulated publish failure")
        real_replace(source, destination)

    monkeypatch.setattr(os, "replace", refuse_publication)
    updated = {**report, "registry_sha256": "c" * 64}
    with pytest.raises(OSError, match="simulated publish failure"):
        obsidian_continuity.build_dashboard(updated, output)

    assert len(moves) == 3
    for path, info in before.items():
        after = path.stat()
        assert (after.st_ino, after.st_mtime_ns) == (info.st_ino, info.st_mtime_ns)
        assert after.st_nlink == info.st_nlink
    assert obsidian_continuity.gate_dashboard(report, output)["ok"]
    assert list(tmp_path.iterdir()) == [output]


def test_dashboard_refuses_unowned_output_and_detects_drift(tmp_path: Path) -> None:
    output = tmp_path / "vault" / "Continuity"
    output.mkdir(parents=True)
    (output / "foreign.md").write_text("not managed\n", encoding="utf-8")
    with pytest.raises(obsidian_continuity.DashboardError, match="not managed"):
        obsidian_continuity.build_dashboard(_report(), output)

    output.rename(tmp_path / "foreign")
    result = obsidian_continuity.build_dashboard(_report(), output)
    assert result["ok"] is True
    (output / "Status.md").write_text("drift\n", encoding="utf-8")
    assert obsidian_continuity.gate_dashboard(_report(), output)["ok"] is False
