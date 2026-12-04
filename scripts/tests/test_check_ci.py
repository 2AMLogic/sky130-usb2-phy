"""`scripts/check-ci.sh` reports the requests it skips by the glob it runs.

Direct tests of the CI runner in a hermetic temp tree: `python3` and `klt`
are stand-ins on a `PATH` holding nothing else, so no toolchain is needed.
The `klt`-missing branch is the one no CI job exercises (the `check-ci` job
installs `klt`), which is how its skip warning came to name five suites
while the request glob matched six (issue #511): the warning has to describe
the skipped set by the same request glob the dispatch loop uses, never by a
hand-kept list of suites.
"""

import os
import re
import subprocess
from collections import Counter
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "check-ci.sh"
REQUEST_GLOB = "verification/request-*.json"
REQUESTS = ("request-a.json", "request-b.json", "request-c.json")


def _write(path: Path, text: str, *, executable: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    if executable:
        path.chmod(0o755)


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    """The runner over three matching requests, with a python3 stand-in."""
    _write(tmp_path / "scripts" / "check-ci.sh", SCRIPT.read_text(), executable=True)
    for name in (*REQUESTS, "not-a-request.json"):
        _write(tmp_path / "verification" / name, "{}\n")
    _write(tmp_path / "bin" / "python3", "#!/bin/sh\nexit 0\n", executable=True)
    return tmp_path


def _stand_in_klt(tree: Path, exit_code: int = 0) -> Path:
    """Put a `klt` on PATH that logs each request it is handed."""
    log = tree / "klt-calls.log"
    _write(
        tree / "bin" / "klt",
        f'#!/bin/sh\nprintf "%s\\n" "$2" >> "{log}"\nexit {exit_code}\n',
        executable=True,
    )
    return log


def _run(tree: Path) -> subprocess.CompletedProcess:
    """Run the copied runner with only its stand-ins and coreutils on PATH."""
    env = {"PATH": os.pathsep.join([str(tree / "bin"), "/bin", "/usr/bin"])}
    return subprocess.run(
        [str(tree / "scripts" / "check-ci.sh")],
        cwd=tree,
        env=env,
        capture_output=True,
        text=True,
    )


def test_missing_klt_warning_names_the_request_glob_and_the_setup_guide(tree):
    result = _run(tree)
    assert "klt not found on PATH" in result.stderr
    assert REQUEST_GLOB in result.stderr
    assert "docs/environment-setup.md" in result.stderr
    assert re.search(r"\btest_\w+", result.stderr) is None, result.stderr


def test_every_matching_request_is_dispatched_exactly_once(tree):
    log = _stand_in_klt(tree)
    result = _run(tree)
    assert result.returncode == 0, result.stderr
    assert Counter(log.read_text().splitlines()) == Counter(
        f"verification/{name}" for name in REQUESTS
    )


def test_a_failing_request_fails_the_run(tree):
    _stand_in_klt(tree, exit_code=1)
    result = _run(tree)
    assert result.returncode == 1
    assert f"FAILED: verification/{REQUESTS[0]}" in result.stderr


def test_a_failing_pytest_layer_fails_the_run(tree):
    _write(tree / "bin" / "python3", "#!/bin/sh\nexit 1\n", executable=True)
    _stand_in_klt(tree)
    result = _run(tree)
    assert result.returncode == 1
