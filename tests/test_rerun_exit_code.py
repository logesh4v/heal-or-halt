"""Issue #1: a re-run is red whenever pytest exits non-zero, even with no collector records."""

from __future__ import annotations

import json
import shutil
from types import SimpleNamespace

from handler import Verdict
from hoh.agent import Group, Run, make_gate, make_tools
from hoh.collect import ROOT

FAILING = "def test_example():\n    assert 1 == 2\n"
# Different length from FAILING on purpose: CPython's timestamp pyc check uses source size,
# and a same-size rewrite within one second would run the stale failing test.
PASSING = "def test_example():\n    assert 1 == 1  # healed\n"
SETUP_ERROR = '''\
import pytest

@pytest.fixture
def broken():
    raise RuntimeError("setup exploded")

def test_example(broken):
    assert True
'''
COLLECTION_ERROR = '''\
import module_that_does_not_exist_hoh

def test_example():
    assert True
'''
PYTEST_EXIT_AFTER_FAILURE = '''\
import pytest

def test_example():
    assert 1 == 2

def test_stop():
    pytest.exit("stop after failure", returncode=0)
'''


def make_workspace(tmp_path, test_source):
    ws = tmp_path / "ws"
    (ws / "tests").mkdir(parents=True)
    shutil.copy(ROOT / "tests" / "conftest.py", ws / "tests" / "conftest.py")
    (ws / "tests" / "test_example.py").write_text(test_source)
    return ws


def assert_rerun_records(run, *, count, phase=None, a11y_diff=None):
    records = [json.loads(p.read_text()) for p in sorted((run.ws / ".hoh" / "rerun").glob("*.json"))]
    assert len(records) == count
    if phase is not None:
        assert [r["phase"] for r in records] == [phase] * count
    if a11y_diff is not None:
        assert [r["state"]["a11y_diff"] for r in records] == [a11y_diff] * count


def healed_run(ws):
    """A call-phase failure the collector saw, then a heal verdict, like the agent's first pass."""
    run = Run("repro", ws=ws)
    baseline = run.run_suite("baseline")
    assert len(baseline) == 1
    assert [r["phase"] for r in baseline] == ["call"]
    assert [r["state"]["a11y_diff"] for r in baseline] == ["(no page snapshot)"]
    run.current = Group(
        locator='get_by_role("button", name="Go")',
        records=list(baseline),
        verdict=Verdict("heal", 0.9, "developer", "locator renamed"),
    )
    run.groups = [run.current]
    run.current.new_name = "Continue"
    return run


def assert_red_and_open_pr_denied(run):
    _, _, rerun_tests, _, _ = make_tools(run)
    message = rerun_tests()
    assert run.current.rerun_green is False
    assert not message.startswith("GREEN")
    gate = make_gate(run)
    decision = gate.before_tool_call(SimpleNamespace(
        tool_use={"name": "open_pr", "input": {"title": "t", "summary": "s"}}))
    assert decision.type == "deny"


def test_setup_error_after_heal_is_red_and_denies_open_pr(tmp_path):
    run = healed_run(make_workspace(tmp_path, FAILING))
    (run.ws / "tests" / "test_example.py").write_text(SETUP_ERROR)
    assert_red_and_open_pr_denied(run)
    assert_rerun_records(run, count=1, phase="setup", a11y_diff="(no page snapshot)")


def test_collection_error_after_heal_is_red_and_denies_open_pr(tmp_path):
    run = healed_run(make_workspace(tmp_path, FAILING))
    (run.ws / "tests" / "test_example.py").write_text(COLLECTION_ERROR)
    assert_red_and_open_pr_denied(run)
    assert_rerun_records(run, count=1, phase="collection", a11y_diff="(no page snapshot)")


def test_no_tests_collected_is_red_and_denies_open_pr(tmp_path):
    run = healed_run(make_workspace(tmp_path, FAILING))
    (run.ws / "tests" / "test_example.py").unlink()
    assert_red_and_open_pr_denied(run)
    assert_rerun_records(run, count=0)


def test_zero_exit_with_failure_record_is_red_and_denies_open_pr(tmp_path):
    run = healed_run(make_workspace(tmp_path, FAILING))
    (run.ws / "tests" / "test_example.py").write_text(PYTEST_EXIT_AFTER_FAILURE)
    assert_red_and_open_pr_denied(run)
    assert_rerun_records(run, count=1, phase="call", a11y_diff="(no page snapshot)")


def test_passing_suite_after_heal_is_green_and_allows_open_pr(tmp_path):
    run = healed_run(make_workspace(tmp_path, FAILING))
    (run.ws / "tests" / "test_example.py").write_text(PASSING)
    _, _, rerun_tests, _, _ = make_tools(run)
    message = rerun_tests()
    assert run.current.rerun_green is True
    assert message.startswith("GREEN")
    decision = make_gate(run).before_tool_call(SimpleNamespace(
        tool_use={"name": "open_pr", "input": {"title": "t", "summary": "s"}}))
    assert decision.type == "proceed"