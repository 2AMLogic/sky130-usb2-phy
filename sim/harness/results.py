"""Request construction and result validation (pure functions, no I/O).

Shared by the runner and the toolchain-free record lint, so "what counts as a
complete, successful grid" is defined once. A grid is complete only if every
matrix tuple appears exactly once, simulated successfully, with every expected
measurement finite and inside the testbench's harness-only bounds.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import matrix as mx
from .integrity import finite as _finite
from . import trim as trimmod

DEFAULT_TIMEOUT_S = 300


class VariantError(ValueError):
    pass


def resolve_tb(tb: dict, variant: str | None = None) -> dict:
    """The effective testbench configuration for a named variant (None = the base experiment).

    A variant may override only `matrix_id`, `claim` and (key by key) `record`; the netlist,
    measurements, trim window and checks are shared, so a variant can never relax a bound.
    The result has no `variants` key and defaults to the 45-point matrix.
    """
    allowed = {"matrix_id", "claim", "record"}
    out = {k: v for k, v in tb.items() if k != "variants"}
    out.setdefault("matrix_id", mx.LEGACY_ID)
    if variant is None:
        return out
    var = (tb.get("variants") or {}).get(variant)
    if not isinstance(var, dict):
        raise VariantError(f"unknown testbench variant {variant!r}")
    extra = set(var) - allowed
    if extra:
        raise VariantError(f"variant {variant!r} may not override {sorted(extra)}")
    for k, v in var.items():
        out[k] = {**(out.get(k) or {}), **v} if k == "record" else v
    return out


def build_request(
    tb: dict,
    matrix: mx.Matrix,
    *,
    backend: str,
    process=None,
    temperature_c=None,
    supply_v=None,
    netlist: str = "body.spice",
    runner_version_check: str | None = None,
    hosts: int | None = None,
) -> dict:
    """The resolved `klt sim` request. Axes default to the full matrix."""
    # A tb.json `measure` entry declares exactly one form (pinned by the
    # per-bench tests): a verbatim `.meas` card (`spice`) or an ngspice
    # expression klt evaluates after the analysis (`expr`, e.g. a derived
    # resistance from raw node voltages) -- graded against `limits` the same
    # way once spec_limits.apply maps a row onto it.
    def _form(m: dict) -> dict:
        return {"expr": m["expr"]} if "expr" in m else {"spice": m["spice"]}

    request = {
        "netlist": netlist,
        "engine": "ngspice",
        "backend": backend,
        "models": {"pdk": matrix.pdk["name"], "lib": matrix.pdk["lib"]},
        "corners": {
            "process": list(process or matrix.process),
            "supply_v": {matrix.supply_source: list(supply_v or matrix.supply_v)},
            "temperature_c": list(temperature_c or matrix.temperature_c),
        },
        "analysis": {"kind": tb["analysis"]["kind"], "args": tb["analysis"].get("args", "")},
        "measurements": [{"name": n, **_form(m)} for n, m in tb["measure"].items()],
        "options": {"timeout_s": int(tb.get("timeout_s", DEFAULT_TIMEOUT_S)), "keep_artifacts": True},
    }
    if runner_version_check:
        request["batch"] = {"runner_version_check": runner_version_check}
    if hosts and hosts > 1:
        request["remote"] = {"hosts": int(hosts)}
    return request


CornerKey = tuple[str, float, float]


def corner_key(c: dict) -> CornerKey | None:
    supply = c.get("supply_v")
    vdd = next(iter(supply.values()), None) if isinstance(supply, dict) else None
    try:
        return mx.key(c.get("process"), c.get("temperature_c"), vdd)
    except (TypeError, ValueError):
        return None


@dataclass
class CornerIndex:
    first: dict[CornerKey, dict]
    last: dict[CornerKey, dict]
    problems: list[str]


def index_corners(report: dict | CornerIndex) -> CornerIndex:
    """Index raw report rows by normalized tuple, or reuse an already indexed report."""
    if isinstance(report, CornerIndex):
        return report
    index = CornerIndex({}, {}, [])
    for row in report.get("corners") or []:
        key = corner_key(row) if isinstance(row, dict) else None
        if key is None:
            index.problems.append("malformed corner entry in report")
            continue
        if key in index.first:
            index.problems.append(f"duplicate corner in report: {mx.corner_id(*key)}")
            # Reinsert so the last sightings stay in report order even when distinct
            # tuples round to the same corner_id for the envelope cross-check.
            del index.last[key]
        else:
            index.first[key] = row
        index.last[key] = row
    return index


def scaled_measurements(samples, definitions: dict) -> dict[str, float]:
    """Select finite (name, raw value) samples and apply the bench's unit scales."""
    return {
        name: float(value) * float(definitions[name].get("scale", 1.0))
        for name, value in samples
        if name in definitions and _finite(value)
    }


def rule_problems(name: str, rule: dict, meas: dict, supply_v: float) -> list[str]:
    """Check one present, scaled measurement against its per-corner rule."""
    v = meas[name] / supply_v if rule.get("per_supply") else meas[name]
    problems = []
    if "min" in rule and v < rule["min"]:
        problems.append(f"{name}={v:g} below min {rule['min']}")
    if "max" in rule and v > rule["max"]:
        problems.append(f"{name}={v:g} above max {rule['max']}")
    if "gt" in rule and not v > rule["gt"]:
        problems.append(f"{name}={v:g} not strictly above {rule['gt']}")
    if "lt" in rule and not v < rule["lt"]:
        problems.append(f"{name}={v:g} not strictly below {rule['lt']}")
    same = rule.get("same_as")
    if same:
        other = meas.get(same["measure"])
        if other is None or abs(meas[name] - other) > float(same.get("tol", 0.0)):
            problems.append(
                f"{name}={meas[name]:g} differs from {same['measure']}="
                f"{other if other is None else format(other, 'g')} "
                f"by more than {same.get('tol', 0.0)}"
            )
    return problems


def evaluate(report: dict | CornerIndex, expected_points, tb: dict) -> tuple[list[dict], list[str]]:
    """Per-point results (in `expected_points` order) and a list of problems.

    problems is empty only for a complete, successful grid: no missing,
    duplicated, unexpected or failed corners; every declared measurement
    present and finite; every `checks` bound satisfied.
    """
    index = index_corners(report)
    problems = index.problems.copy()
    want = [mx.key(*p) for p in expected_points]
    for k in sorted(set(index.first) - set(want)):
        problems.append(f"unexpected corner in report: {mx.corner_id(*k)}")

    # Fail closed: every configured trim input must be a declared measurement, else the
    # existential check could be silently skipped. One problem, not one per input/corner.
    trim_cfg_missing: list[str] = []
    trim_names: list[str] = []  # per-code voltage measurements, in code order
    if tb.get("trim"):
        tc = tb["trim"]
        try:
            trim_names = [f"{tc['measure_prefix']}{i:02d}_v" for i in range(int(tc["codes"]))]
            trim_cfg_missing = [n for n in trim_names if n not in tb["measure"]]
            if not trim_names:
                trim_cfg_missing = ["<no trim codes configured>"]
        except (KeyError, TypeError, ValueError):
            trim_cfg_missing = ["<malformed trim block: needs measure_prefix and codes>"]
        if trim_cfg_missing:
            problems.append(f"trim block references undeclared measurement(s) {trim_cfg_missing}; "
                            "best-code analysis cannot run")

    results: list[dict] = []
    for k in want:
        cid = mx.corner_id(*k)
        c = index.first.get(k)
        if c is None:
            problems.append(f"{cid}: missing from report")
            results.append({"corner_id": cid, "status": "missing", "measurements": {}})
            continue
        samples = (
            (m.get("name"), m.get("value")) for m in c.get("measurements") or [] if isinstance(m, dict)
        )
        meas = scaled_measurements(samples, tb["measure"])
        status = "ok"
        if c.get("status") not in ("pass",):
            status = "failed"
            problems.append(f"{cid}: simulation status {c.get('status')!r}")
        absent = [n for n in tb["measure"] if n not in meas]
        if absent:
            status = "failed"
            problems.append(f"{cid}: missing or non-finite measurement(s) {absent}")
        # Optional existential best-trim evaluation (see harness/trim.py): derived per-code
        # resistances, best code, steps; the corner fails unless some code is inside the window.
        if trim_cfg_missing:
            status = "failed"  # reported once above; best_code is not derived
        elif tb.get("trim"):
            raw = [meas.get(n) for n in trim_names]
            # Missing/non-finite code measurements were already reported above; do not repeat.
            derived, tprob = trimmod.analyse(raw, k[2], tb["trim"]) if None not in raw else ({}, [])
            meas.update(derived)
            for tp in tprob:
                status = "failed"
                problems.append(f"{cid}: {tp}")
        for name, rule in (tb.get("checks") or {}).items():
            if meas.get(name) is not None:
                for problem in rule_problems(name, rule, meas, k[2]):
                    status = "failed"
                    problems.append(f"{cid}: {problem}")
        results.append({"corner_id": cid, "status": status, "measurements": meas})

    for name, rule in (tb.get("checks") or {}).items():
        if "min_spread_pct" not in rule:
            continue
        vals = [r["measurements"][name] / (mx_supply(r["corner_id"]) if rule.get("per_supply") else 1.0)
                for r in results if name in r["measurements"]]
        if len(vals) > 1 and max(vals) > 0:
            spread = (max(vals) - min(vals)) / (sum(vals) / len(vals)) * 100.0
            if spread < rule["min_spread_pct"]:
                problems.append(
                    f"{name} spread {spread:.2f}% < {rule['min_spread_pct']}%: "
                    "corner sections / temperature did not take effect"
                )
    return results, problems


def mx_supply(corner_id: str) -> float:
    """Supply (V) parsed back out of a `<process>_<temp>c_<supply>v` id."""
    return float(corner_id.rsplit("_", 1)[1][:-1])


def job_id(report: dict):
    """The batch job id from the report envelope, or None."""
    remote = (report.get("environment") or {}).get("remote")
    if isinstance(remote, dict) and isinstance(remote.get("fleet"), list):  # sharded run: one job per host
        ids = [str(m["job_id"]) for m in remote["fleet"] if isinstance(m, dict) and m.get("job_id")]
        return ",".join(ids) if ids and len(ids) == len(remote["fleet"]) else None
    if isinstance(remote, dict):
        for k in ("job_id", "jobId", "id", "batch_job_id"):
            if remote.get(k):
                return str(remote[k])
    elif isinstance(remote, str) and remote:
        return remote
    return None
