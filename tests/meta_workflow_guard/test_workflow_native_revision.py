"""The live bd fork bumps a top-level `revision` counter on every write (ga-7pp6).

Begin, coordinate (note, create, depend) and dispatch compare a Bead before and
after their own write. The bump is a native consequence of that write, like
`updated_at`, and must not read as an unexpected delta. A no-write comparison
(`untouched`) still treats it as a change.
"""

from pathlib import Path

import pytest

from test_gas_city_workflow_transitions import _fixture_project, begin
from test_workflow_coordinate import LedgerRunner

import workflow_dispatch  # noqa: E402 - the transitions module puts the scripts on sys.path.
from workflow_common import WorkflowError
from workflow_coordinate import coordinate

TARGET = "future-project/worker"


class RevisionRunner(LedgerRunner):
    """A fake store whose every write bumps the written Bead's `revision`."""

    def run(self, argv, *, cwd=None, env=None, check=True):
        args = list(argv)
        result = super().run(args, cwd=cwd, env=env, check=check)
        if args and args[0].endswith("/gc") and "bd" in args:
            index = args.index("bd") + 1
            target = None
            if args[index] == "update":
                target = args[index + 1]
            elif args[index : index + 2] == ["dep", "add"]:
                target = args[index + 2]
            if target in self.beads:
                bead = self.beads[target]
                bead["revision"] = str(int(bead.get("revision", "0")) + 1)
        return result


@pytest.mark.parametrize(
    "action,fields",
    [
        ("note", {"text": "Evidence captured"}),
        ("create", {"title": "Repair", "description": "Scope", "acceptance": "Proof"}),
        ("depend", {"blocker": "ga-other"}),
    ],
)
def test_native_revision_bump_is_not_an_unexpected_delta(tmp_path, action, fields):
    root, registry = _fixture_project(tmp_path)
    runner = RevisionRunner()
    for bead in runner.beads.values():
        bead["revision"] = "100"
    result = begin(root, "ga-test", slug="fixture", goals=[], registry=registry, runner=runner)
    assert runner.beads["ga-test"]["revision"] != "100"
    worktree = Path(result["spec"]["worktree"])
    first = coordinate(worktree, "ga-test", action, fields, runner, registry=registry)
    second = coordinate(worktree, "ga-test", action, fields, runner, registry=registry)
    assert first["status"] == "applied" and second["status"] == "unchanged"


def test_revision_bump_does_not_hide_a_real_extra_delta(tmp_path):
    root, registry = _fixture_project(tmp_path)
    runner = RevisionRunner()
    result = begin(root, "ga-test", slug="fixture", goals=[], registry=registry, runner=runner)
    runner.corrupt_write = True
    with pytest.raises(WorkflowError, match="non-note"):
        coordinate(
            Path(result["spec"]["worktree"]), "ga-test", "note", {"text": "Proof"}, runner,
            registry=registry,
        )


def test_the_native_revision_bump_is_part_of_the_route_delta():
    before = {
        "id": "ga-x.1",
        "title": "t",
        "status": "open",
        "metadata": {},
        "updated_at": "a",
        "revision": "100",
    }
    route = {**before, "metadata": {"gc.routed_to": TARGET}, "updated_at": "b", "revision": "101"}
    assert workflow_dispatch.routed(before, route, TARGET)
    assert not workflow_dispatch.routed(before, {**route, "title": "changed"}, TARGET)
    # A revision is changed by a write, never removed.
    without = {key: value for key, value in route.items() if key != "revision"}
    assert not workflow_dispatch.routed(before, without, TARGET)
    # Nothing was written, so the bump still means the child was touched.
    assert not workflow_dispatch.untouched(before, {**before, "revision": "101"})
