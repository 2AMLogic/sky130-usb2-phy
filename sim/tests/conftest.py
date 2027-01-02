import functools
import importlib.util
import re
import sys
from collections.abc import Iterable
from pathlib import Path

SIM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM))


import builtins  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import shutil  # noqa: E402

import pytest  # noqa: E402

from harness import evidence_store as _es, matrix as _mx  # noqa: E402
from harness.integrity import sha256_file  # noqa: E402


def store_entry(name, data):
    """One manifest entry as klt writes it for `data` stored under `name`; with `name` None the
    entry has no name at all."""
    import hashlib

    sha = hashlib.sha256(data).hexdigest()
    entry = {"sha256": sha, "size": len(data), "kind": "evidence",
             "producer": {"tool": "klt", "version": "test", "loom.repo": "o/r", "commit": None},
             "uri": f"artifact:evidence/o__r/{sha}"}
    return entry if name is None else {**entry, "name": name}


def fake_put_files(paths, prefix, root, manifest, *, newline=None, extra=()):
    """Stand-in for the one `klt artifact put` of a run: writes a valid manifest once, with an entry
    per path named `<prefix>/<its path under root>`, and touches no network. `newline` is the
    manifest's line ending as `open` takes it: the host's own by default. `extra` is
    `(member, bytes)` pairs klt was never given: each adds a last entry named `<prefix>/<member>`,
    or one without a name when `member` is None."""
    entries = [store_entry(f"{prefix}/{Path(path).relative_to(root).as_posix()}", Path(path).read_bytes())
               for path in paths]
    entries += [store_entry(member and f"{prefix}/{member}", data) for member, data in extra]
    manifest.write_text(json.dumps({"schema_version": 1, "entries": entries}, indent=2) + "\n", newline=newline)


def publish_during_upload(monkeypatch, path: Path, data: bytes) -> None:
    """Another run with the same id publishes `data` at `path` while this run uploads: the file
    appears after the run's checks for existing evidence and before its own publication. The
    upload itself then succeeds as `fake_put_files` does."""
    def put(paths, prefix, root, manifest):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        fake_put_files(paths, prefix, root, manifest)

    monkeypatch.setattr(_es, "put_files", put)


@pytest.fixture(autouse=True)
def no_real_artifact_store(monkeypatch):
    """No test may reach the real artifact broker: stub the store client for every test."""
    monkeypatch.delenv(_es.BROKER_ENV, raising=False)
    monkeypatch.setattr(_es, "preflight", lambda: None)
    monkeypatch.setattr(_es, "put_files", fake_put_files)
    monkeypatch.setattr(_es.subprocess, "run", _guard(_es.subprocess.run))


def _guard(real):
    def run(cmd, *a, **k):
        if isinstance(cmd, list) and cmd[:3] == [_es.KLT, "artifact", "put"]:
            raise AssertionError("a test reached the real `klt artifact put`")
        return real(cmd, *a, **k)
    return run


def copy_committed_record(src_exp: Path, dst_exp: Path, rid: str) -> None:
    """Copy one self-contained committed record (`records/<rid>.md`,
    `netlist-snapshots/<rid>.spice`, `corners/<rid>/`) into a scratch experiment
    tree, without the rest of the append-only history."""
    (dst_exp / "records").mkdir(parents=True, exist_ok=True)
    (dst_exp / "netlist-snapshots").mkdir(parents=True, exist_ok=True)
    shutil.copy(src_exp / "records" / f"{rid}.md", dst_exp / "records" / f"{rid}.md")
    shutil.copy(src_exp / "netlist-snapshots" / f"{rid}.spice",
                dst_exp / "netlist-snapshots" / f"{rid}.spice")
    shutil.copytree(src_exp / "corners" / rid, dst_exp / "corners" / rid)


def reseal_committed_record(exp: Path, rid: str, manifest: dict, members: Iterable[str]) -> None:
    """Rehash the selected members of a scratch record and cite the updated manifest in Links."""
    cdir = exp / "corners" / rid
    for name in members:
        manifest["files"][name] = sha256_file(cdir / name)
    manifest_path = cdir / "evidence.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    record = exp / "records" / f"{rid}.md"
    citation = f"evidence.json sha256 `{sha256_file(manifest_path)}`"
    record.write_text(re.sub(r"evidence\.json sha256 `[0-9a-f]{64}`", citation, record.read_text()))


def track_opens(monkeypatch, paths, replacement: bytes | None = None, reads_only: bool = False) -> list[Path]:
    """Record every open of a path in `paths` -- `Path.open` (`read_text` / `read_bytes`) and the
    builtin `open` alike -- in the order opened. With `replacement`, every read after the first
    is served those bytes instead of the file: what a file replaced between two reads looks like
    to code that opens it twice. With `reads_only`, an open for writing is neither recorded nor
    counted as a read: a file `shutil.copytree` writes before the code under test reads it."""
    paths = set(paths)
    real_path_open, real_open = Path.open, builtins.open
    opened = []

    def swapped(path, mode):
        if reads_only and mode not in ("r", "rb"):
            return None
        opened.append(path)
        if replacement is not None and len(opened) > 1 and mode in ("r", "rb"):
            return io.BytesIO(replacement) if "b" in mode else io.TextIOWrapper(io.BytesIO(replacement))
        return None

    def path_open(self, mode="r", *args, **kwargs):
        if self in paths:
            served = swapped(self, mode)
            if served is not None:
                return served
        return real_path_open(self, mode, *args, **kwargs)

    def builtin_open(file, mode="r", *args, **kwargs):
        if isinstance(file, Path) and file in paths:
            served = swapped(file, mode)
            if served is not None:
                return served
        return real_open(file, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", path_open)
    monkeypatch.setattr(builtins, "open", builtin_open)
    return opened


def track_calls(monkeypatch, owner, name: str) -> list:
    """Record the positional arguments of every call to `owner.name`, which keeps its real
    behaviour. The entry is appended before the call runs, so one that raises is counted too."""
    real, calls = getattr(owner, name), []

    def counted(*args, **kwargs):
        calls.append(args)
        return real(*args, **kwargs)

    monkeypatch.setattr(owner, name, counted)
    return calls


# ---- synthetic `klt sim` report builders shared by the analog self-tests ----
# One pinned envelope shape: when the report `klt sim` emits gains or renames a
# field, this is the single place to update.

RL = 15000.0  # the full-speed host load a D+ pull-up drives (ohm)


def pullup_ladder(base, step=52.0):
    """A synthetic 16-code pull-up resistance ladder (ohm); code 0 = maximum resistance."""
    return [base - k * step for k in range(16)]


def v_of(r, vpu, load=RL):
    """V(DP) for an effective pull-up resistance r into `load` ohm to ground."""
    return vpu * load / (load + r)


def meas(rep, idx, name):
    """The measurement entry `name` in corner `idx` of a synthetic report."""
    return next(m for m in rep["corners"][idx]["measurements"] if m["name"] == name)


def corner_envelope(point, measurements):
    """One `klt sim` corner envelope; `measurements` is the per-corner {name: value} dict."""
    p, t, v = point
    return {
        "corner_id": f"{p}/{v:.3f}V/{t:g}C", "process": p, "supply_v": {"vsup": v},
        "temperature_c": float(t), "status": "pass",
        "measurements": [{"name": n, "value": x, "status": "pass"} for n, x in measurements.items()],
        "artifacts": {"log": None},
    }


def full_environment(matrix):
    """The environment block a real batch run stamps (engine version, job id, PDK hashes)."""
    return {"engine_version": "46", "remote": {"job_id": "klt-sim-test"},
            "models_lib_sha256": matrix.pdk["lib_sha256"], "netlist_sha256": "x"}


def full_provenance(matrix):
    """The provenance block a real batch run stamps."""
    return {"pdk": {"version": "open_pdks " + matrix.pdk["open_pdks_commit"]}}


def synthetic_report(matrix, values_for, *, tamper=None, environment=None, provenance=None):
    """A full synthetic `klt sim` report over `matrix`; `values_for(p, t, v)` returns each
    corner's {name: value} dict, already scaled the way the block's testbench expects."""
    corners = [corner_envelope(pt, values_for(*pt)) for pt in matrix.points()]
    rep = {"status": "pass", "corners": corners,
           "environment": environment or {"remote": {"job_id": "j"}}}
    if provenance:
        rep["provenance"] = provenance
    if tamper:
        tamper(rep)
    return rep


def stage_synthetic_outputs(rep, log_dir, run_dir, request):
    """What a successful `klt sim` stub leaves behind, applied to `rep` in place: one dummy
    ngspice log per corner under `log_dir`, and the digest of the netlist that the decoded
    `request` names in `run_dir`."""
    for c in rep["corners"]:
        log = log_dir / f"{c['process']}{c['temperature_c']}{c['supply_v']['vsup']}.log"
        log.write_text("ngspice log\n")
        c["artifacts"] = {"log": str(log)}
    rep["environment"]["netlist_sha256"] = sha256_file(run_dir / request["netlist"])


# ---- leaf pex bench configurations shared by the pex equivalence + runner self-tests ----

def load_entry(bench):
    """Load one leaf's run.py as a module."""
    spec = importlib.util.spec_from_file_location(f"{bench.replace('-', '_')}_run",
                                                  SIM / bench / "run.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@functools.cache
def _decoded_report(path):
    return json.loads(path.read_text())


def reference_of(cfg):
    """The committed reference report a `Bench` config selects, decoded once per
    pytest process and shared by every caller of every suite: read it, never edit
    it in place. A test that perturbs a part of it copies that part first."""
    return _decoded_report(cfg.reference_report)


# ---- synthetic `klt pex` envelope shared by the pex equivalence + runner self-tests ----
# One pinned envelope shape: when the envelope `klt pex` emits gains or renames a
# field, this is the single place to update.

def pex_envelope(reference, corners, measurements):
    """A synthetic `klt pex` envelope: one delta row per (corner, measurement) of
    `corners` x `measurements`, in that order, each leg lifting its value verbatim
    from the committed `klt sim` reference report -- the shape a schematic leg that
    matches the record has. `corners` are corner ids of that reference, requested
    by the bench or not. The lookup is deliberately not
    `pex_equivalence.committed_values`: a fixture read through the gate's own
    parser would inherit a regression in it."""
    values = {(c["corner_id"], m["name"]): m["value"]
              for c in reference["corners"] for m in c["measurements"]}
    delta = [{"corner_id": cid, "spec_row": name,
              "schematic_value": values[(cid, name)],
              "extracted_value": values[(cid, name)], "status": "pass"}
             for cid in corners for name in measurements]
    return {"status": "pass", "corner_count": len(corners), "delta": delta,
            "passed": len(delta), "failed": 0, "errored": 0}


# ---- run manifest + record-render arguments shared by the record-text self-tests ----
# One place that knows the fixed run-manifest keys `runner.render_record` reads.

RECORD_ID = "20260101-000000-abcdef0"
#: A synthetic published store citation: (manifest sha256, store rows).
RECORD_STORED = ("0" * 64, [{"name": "evidence.json", "size": 1, "sha256": "1" * 64}])


def render_manifest(experiment, matrix, status, measurements, problems=(), job_id="j",
                    result_status="ok"):
    """A synthetic run manifest. `measurements` is a {name: value} dict, or a callable
    taking the (process, temperature, supply) point and returning one."""
    per_point = measurements if callable(measurements) else (lambda _p: measurements)
    return {"experiment": experiment, "status": status,
            "results": [{"corner_id": _mx.corner_id(*p), "status": result_status,
                         "measurements": dict(per_point(p))} for p in matrix.points()],
            "axes": {"process": list(matrix.process), "temperature_c": list(matrix.temperature_c),
                     "supply_v": list(matrix.supply_v)},
            "problems": list(problems), "backend": "batch", "job_id": job_id, "klt_version": "k",
            "engine_version": "46", "pdk": {}, "git": {"head": "h", "dirty": False},
            "started_utc": "t", "author": "a"}


def render(manifest, tb, **kw):
    """`runner.render_record` over a manifest and a testbench's claim/record metadata."""
    from harness import runner
    parts = {"claim": tb["claim"], "supersedes": "", "record_meta": tb.get("record") or {}, **kw}
    return runner.render_record(RECORD_ID, manifest, RECORD_STORED, parts)
