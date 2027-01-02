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
        "netlist": "body.spice",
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
            codes = int(tc["codes"])
            if codes > 0:
                trim_names = trimmod.voltage_names(tc["measure_prefix"], codes)
                trim_cfg_missing = [n for n in trim_names if n not in tb["measure"]]
            else:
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
        diagnostics: list[str] = []
        if c.get("status") not in ("pass",):
            diagnostics.append(f"simulation status {c.get('status')!r}")
        absent = [n for n in tb["measure"] if n not in meas]
        if absent:
            diagnostics.append(f"missing or non-finite measurement(s) {absent}")
        # Optional existential best-trim evaluation (see harness/trim.py): derived per-code
        # resistances, best code, steps; the corner fails unless some code is inside the window.
        # An invalid trim block was reported once above; best_code is not derived.
        if tb.get("trim") and not trim_cfg_missing:
            raw = [meas.get(n) for n in trim_names]
            # Missing/non-finite code measurements were already reported above; do not repeat.
            derived, tprob = trimmod.analyse(raw, k[2], tb["trim"]) if None not in raw else ({}, [])
            meas.update(derived)
            diagnostics.extend(tprob)
        for name, rule in (tb.get("checks") or {}).items():
            if meas.get(name) is not None:
                diagnostics.extend(rule_problems(name, rule, meas, k[2]))
        problems.extend(f"{cid}: {d}" for d in diagnostics)
        status = "failed" if diagnostics or trim_cfg_missing else "ok"
        results.append({"corner_id": cid, "status": status, "measurements": meas})

    for name, rule in (tb.get("checks") or {}).items():
        if "min_spread_pct" not in rule:
            continue
        # `results` holds one row per `want` tuple, in order (placeholders for missing corners).
        vals = [r["measurements"][name] / (k[2] if rule.get("per_supply") else 1.0)
                for k, r in zip(want, results) if name in r["measurements"]]
        if len(vals) > 1 and max(vals) > 0:
            spread = (max(vals) - min(vals)) / (sum(vals) / len(vals)) * 100.0
            if spread < rule["min_spread_pct"]:
                problems.append(
                    f"{name} spread {spread:.2f}% < {rule['min_spread_pct']}%: "
                    "corner sections / temperature did not take effect"
                )
    return results, problems


def batch_hosts(report: dict) -> tuple[list[dict], list[str]]:
    """The batch hosts a report says it ran on, in report order, and their job ids.

    A one-job report carries its job under `environment.remote`; a sharded one (`remote.hosts`
    > 1) lists one entry per host under `environment.remote.fleet`. The corner records and the
    Monte Carlo records both read the hosts here, so they agree on which hosts a report names
    and on whether it carries an id for each. A fleet entry that is not an object keeps its
    position as an empty one: a caller that checks every host checks that position too. The id
    list is all or nothing -- one id per host, or empty when any host lacks one. A report with
    no remote metadata, or an empty fleet, has no host.
    """
    remote = (report.get("environment") or {}).get("remote")
    if not isinstance(remote, dict):
        return [], []
    jobs = remote["fleet"] if isinstance(remote.get("fleet"), list) else [remote]
    hosts = [job if isinstance(job, dict) else {} for job in jobs]
    ids = [str(host["job_id"]) for host in hosts if host.get("job_id")]
    return hosts, ids if len(ids) == len(hosts) else []


def job_id(report: dict) -> str | None:
    """The batch job id from the report envelope, or None. A sharded run joins every host's id."""
    return ",".join(batch_hosts(report)[1]) or None
