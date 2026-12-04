"""Tests for the covenant contract flagship demo.

A savings circle expressed as one rite with a declared intent and a
checkable contract, sealed on the covenant ledger only after the
contract is kept. A kept contract passes every clause and seals. A
broken contract fails the run and is never sealed. Everything runs
inside a copied examples/ tree, so the real covenant chain beside
the repo is never touched.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SCROLL = "examples/covenant_contract.god"


@pytest.fixture()
def examples_tree(tmp_path):
    """Copy the whole examples/ tree into tmp_path; return tmp_path."""
    shutil.copytree(REPO / "examples", tmp_path / "examples")
    return tmp_path


def _run_cli(*argv, cwd):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO) + os.pathsep + env.get("PYTHONPATH", "")
    return subprocess.run(
        [sys.executable, "-m", "godcode", *argv],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


def _break(tree, old, new):
    scroll = tree / SCROLL
    text = scroll.read_text(encoding="utf-8")
    assert old in text
    scroll.write_text(text.replace(old, new), encoding="utf-8")


def test_kept_contract_passes_every_clause_sandboxed(examples_tree):
    proc = _run_cli("run", "--sandbox", "--json", SCROLL, cwd=examples_tree)
    assert proc.returncode == 0, proc.stderr
    doc = json.loads(proc.stdout)
    assert doc["ok"] is True
    assert doc["output"] == [
        "5 members each brought 100.",
        "The circle gathered 500.",
        "The covenant is sealed.",
    ]
    assert [c["kind"] for c in doc["contracts"]] == [
        "REQUIRE", "REQUIRE", "NEVER", "ENSURE", "NEVER",
    ]
    assert all(c["passed"] for c in doc["contracts"])
    assert all(c["rite"] == "gather_circle" for c in doc["contracts"])
    (intent,) = doc["intents"]
    assert intent["rite"] == "gather_circle"
    assert intent["aligned"] is True
    assert doc["permissions"]["seal"] is True
    # A sandboxed run binds no ledger, so nothing is recorded.
    assert doc["seals"] == []


def test_kept_contract_seals_and_the_chain_verifies(examples_tree):
    proc = _run_cli("run", "--json", SCROLL, cwd=examples_tree)
    assert proc.returncode == 0, proc.stderr
    doc = json.loads(proc.stdout)
    assert doc["ok"] is True
    (seal,) = doc["seals"]
    assert seal["block"] == 0
    assert len(seal["hash"]) == 64
    assert (examples_tree / "covenant.chain").exists()

    verify = _run_cli("ledger", "verify", "--json", cwd=examples_tree)
    assert verify.returncode == 0, verify.stderr
    verdict = json.loads(verify.stdout)
    assert verdict["ok"] is True
    assert verdict["covenant"]["ok"] is True


def test_broken_require_fails_before_the_body_speaks(examples_tree):
    _break(examples_tree, "gather_circle(5, 100)", "gather_circle(0, 100)")
    proc = _run_cli("run", "--sandbox", "--json", SCROLL, cwd=examples_tree)
    assert proc.returncode == 1
    doc = json.loads(proc.stdout)
    assert doc["ok"] is False
    assert doc["error"]["code"] == "CONTRACT_ERROR"
    assert doc["output"] == []
    assert doc["seals"] == []
    (record,) = doc["contracts"]
    assert record == {"rite": "gather_circle", "kind": "REQUIRE",
                      "text": "members > 0", "passed": False}


def test_broken_ensure_fails_and_is_never_sealed(examples_tree):
    _break(examples_tree, "gather_circle(5, 100)", "gather_circle(5, 90)")
    proc = _run_cli("run", "--json", SCROLL, cwd=examples_tree)
    assert proc.returncode == 1
    doc = json.loads(proc.stdout)
    assert doc["ok"] is False
    assert doc["error"]["code"] == "CONTRACT_ERROR"
    assert "The circle gathered 450." in doc["output"]
    assert "The covenant is sealed." not in doc["output"]
    assert doc["seals"] == []
    ensure = [c for c in doc["contracts"] if c["kind"] == "ENSURE"]
    assert ensure == [{"rite": "gather_circle", "kind": "ENSURE",
                       "text": "total == 500", "passed": False}]
    # The seal line stands after the invocation, so a broken
    # covenant leaves no chain behind.
    assert not (examples_tree / "covenant.chain").exists()
