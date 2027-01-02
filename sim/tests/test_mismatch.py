"""Toolchain-free tests for the mismatch Monte Carlo harness and its record lint.

No klt, ngspice or PDK: reports and yield documents are synthetic. They prove the grading
and the lint *reject* the ways a Monte Carlo record can be wrong (insufficient samples, an
undetected negative control, a measurement mismatch did not move, an unpinned PDK, a control
deck that is not the nominal deck plus the declared skew, a pairing hash that does not pin its
report); they say nothing about the circuits, which is the recorded campaign.
"""

import copy
import hashlib
import json
import shutil
from collections import Counter
from pathlib import Path

import pytest

import make_driver_pex_tb
from harness import evidence_lint as el, matrix as mx, mismatch as mm, mismatch_lint as ml, runner
from harness.integrity import sha256_bytes as sha
from conftest import track_opens
from test_pdk_pin import NEW, approved_library, fake_tree

SIM = Path(__file__).resolve().parents[1]
PINS = json.loads((SIM / "pdk-pins.json").read_text())["current"]
EXPERIMENTS = ("diff-receiver-mismatch", "se-receiver-mismatch", "driver-matching-mismatch", "dplus-pullup-mismatch")


# ---------------------------------------------------------------- committed declarations


@pytest.mark.parametrize("name", EXPERIMENTS)
def test_committed_specs_are_wellformed(name):
    exp = SIM / name
    spec = mm.load_spec(exp)
    mc = spec["monte_carlo"]
    assert mc["vary"] == "mismatch" and isinstance(mc["seed"], int)
    # n must be able to support the declared target yield at the declared confidence with zero failures
    import math
    y = spec["yield"]
    need = math.ceil(math.log((1 - y["confidence"]) / 2) / math.log(y["target_yield"]))
    assert mc["n"] >= need, f"n={mc['n']} cannot support target_yield {y['target_yield']} (needs {need})"
    for c in spec["corners"]:
        assert c["process"].endswith("_mm")
    nominals: dict[tuple[str, ...], str] = {}
    for rcv in spec["receivers"]:
        assert set(rcv["limits"]) <= set(rcv["measure"])  # helper measurements (edge times, per-code R) carry no limit
        assert set(rcv["control"]["must_detect"]) <= set(rcv["limits"])
        assert set(rcv["spread_measures"]) <= set(rcv["limits"])
        nominal, control = mm.build_body(exp, rcv, False, nominals), mm.build_body(exp, rcv, True, nominals)
        assert nominal != control
        # the control differs from the nominal deck by the declared replacements only
        assert len(nominal.splitlines()) == len(control.splitlines())


@pytest.mark.parametrize("name", EXPERIMENTS)
def test_committed_binding_corners_are_the_45_point_extremes(name):
    spec = mm.load_spec(SIM / name)
    got = {c["id"]: (c["process"], c["temperature_c"], c["supply_v"]) for c in spec["corners"]}
    want = {
        "diff-receiver-mismatch": {"binding": ("sf_mm", 100.0, 3.0)},
        "se-receiver-mismatch": {"binding": ("ff_mm", 100.0, 3.0)},
        "driver-matching-mismatch": {"fs100v36": ("fs_mm", 100.0, 3.6), "sf40v36": ("sf_mm", -40.0, 3.6),
                                     "fs100v30": ("fs_mm", 100.0, 3.0)},
        "dplus-pullup-mismatch": {"binding": ("ff_mm", 100.0, 3.3)},
    }[name]
    for cid, corner in want.items():
        assert got[cid] == corner


def test_pullup_mm_netlist_is_fresh():
    import subprocess
    import sys
    script = SIM / "dplus-pullup-mismatch" / "testbench" / "make_mm_netlist.py"
    assert subprocess.run([sys.executable, str(script), "--check"]).returncode == 0


def test_request_is_batch_staged_mismatch_only():
    spec = mm.load_spec(SIM / "diff-receiver-mismatch")
    rcv, corner = spec["receivers"][0], spec["corners"][1]
    nominal = mm.build_request(spec, rcv, corner, False, "n.spice")
    control = mm.build_request(spec, rcv, corner, True, "c.spice")
    assert nominal["backend"] == "batch" and nominal["options"]["stage_model_inputs"] is True
    assert nominal["monte_carlo"] == {"n": 400, "seed": 166, "vary": "mismatch"}
    assert control["monte_carlo"]["n"] == spec["monte_carlo"]["n_control"]
    assert control["monte_carlo"]["seed"] == nominal["monte_carlo"]["seed"]
    assert nominal["corners"]["process"] == ["sf_mm"]


def test_control_replacement_must_match_exactly_once(tmp_path):
    exp = tmp_path / "e"
    (exp / "testbench").mkdir(parents=True)
    (exp / "testbench/t.spice").write_text("* t\n.param skew_v=0\n.param skew_v=0\n")
    rcv = {"id": "r", "netlist": "t.spice", "control": {"replace": [{"find": ".param skew_v=0\n", "with": "x\n"}]}}
    with pytest.raises(mm.MismatchError):
        mm.build_body(exp, rcv, True, {})
    (exp / "testbench/t.spice").write_text("* t\n")
    with pytest.raises(mm.MismatchError):
        mm.build_body(exp, rcv, True, {})


def test_build_body_normalizes_deck_and_include_newlines(tmp_path):
    tb_dir = tmp_path / "testbench"
    tb_dir.mkdir()
    (tb_dir / "t.spice").write_bytes(b"* deck\r\n")
    (tb_dir / "r.inc").write_bytes(b"* resistor\rR1 a b 50\r\n")
    rcv = {"id": "r", "netlist": "t.spice", "include": ["r.inc"],
           "control": {"replace": [{"find": "R1 a b 50\n", "with": "R1 a b 75\n"}]}}
    prefix = b"* deck\n\n* ---- included: r.inc ----\n* resistor\n"
    nominals: dict[tuple[str, ...], str] = {}
    assert mm.build_body(tmp_path, rcv, False, nominals) == prefix + b"R1 a b 50\n"
    assert mm.build_body(tmp_path, rcv, True, nominals) == prefix + b"R1 a b 75\n"


# ---- one assembly of each nominal deck per run (#968) ----


def stage(monkeypatch, sim, work, experiment, only=None, submitted=None):
    """Stage an unrecorded run of `experiment` under `sim` with the PDK check stubbed to find the
    pinned library, stopping at the batch submission, whose command line is appended to `submitted`
    if that is given. Returns ({stem: deck bytes}, {stem: request})."""
    monkeypatch.setattr(mx, "SIM_DIR", sim)
    monkeypatch.setattr(runner, "WORK_DIR", work)
    monkeypatch.setattr(runner, "allocate_record_id", lambda records_dir, now: RID)
    monkeypatch.setattr(runner, "check_env_with_sections",
                        lambda matrix: ({**PINS, "lib": mx.NGSPICE_LIB, "path": "/pdk/sky130A"},
                                        ["tt_mm", "ff_mm", "fs_mm", "sf_mm"]))

    def submit(cmd, cwd, env=None):
        if submitted is not None:
            submitted.append(cmd)
        raise RuntimeError("submitted")

    monkeypatch.setattr(mm, "_run", submit)
    with pytest.raises(RuntimeError, match="submitted"):
        mm.run(experiment, "klt", None, 4, False, only)
    d = work / experiment / RID
    return ({p.name.removesuffix(".spice"): p.read_bytes() for p in d.glob("*.spice")},
            {p.name.removesuffix(".request.json"): json.loads(p.read_text()) for p in d.glob("*.request.json")})


@pytest.mark.parametrize("name", EXPERIMENTS)
def test_the_job_count_reaches_klt_only_in_the_staged_request(name, tmp_path, monkeypatch, capsys):
    """`remote_hosts` in mc.json is the one place a campaign's fleet job count is set. It reaches klt
    in the staged request, which is the file a record archives: several jobs for a 400-sample
    request, none named for its control. The command line names those requests and nothing klt
    would apply over them, and the runner takes no `--hosts` to put there (#1993)."""
    hosts = mm.load_spec(SIM / name)["remote_hosts"]
    assert hosts["nominal"] > 1 == hosts["control"]
    submitted: list[list[str]] = []
    _, requests = stage(monkeypatch, SIM, tmp_path, name, submitted=submitted)
    assert {stem: r.get("remote") for stem, r in requests.items()} == {
        stem: {"hosts": hosts["nominal"]} if stem.endswith("-nominal") else None for stem in requests}
    (cmd,) = submitted
    assert {a for a in cmd if a.endswith(mm.REQUEST_SUFFIX)} == {f"{s}{mm.REQUEST_SUFFIX}" for s in requests}
    assert [a for a in cmd if not a.endswith(mm.REQUEST_SUFFIX)] == [
        "klt", "sim", "--batch-set", "--max-in-flight", "4", "-o", "out", "--format", "json"]
    import run_mismatch
    with pytest.raises(SystemExit):
        run_mismatch.main([name, "--hosts", "2", "--no-write"])
    assert "unrecognized arguments: --hosts 2" in capsys.readouterr().err and len(submitted) == 1


def driver_sources():
    """The driver spec, its testbench and its one include as the runner opens them, and the nominal
    deck they assemble to."""
    tb_dir = SIM / "driver-matching-mismatch" / "testbench"
    spec = mm.load_spec(tb_dir.parent)
    inc = spec["receivers"][0]["include"][0]
    tb, netlist = tb_dir / "driver_mc_tb.spice", tb_dir / inc
    return spec, tb, netlist, tb.read_text() + f"\n* ---- included: {inc} ----\n" + netlist.read_text()


def driver_deck(spec, nominal, stem):
    """The deck campaign `stem` must stage: `nominal`, plus its receiver's declared load in a control."""
    rcv = next(r for r in spec["receivers"] if stem.startswith(f"{r['id']}-"))
    (rep,) = rcv["control"]["replace"]
    return (nominal.replace(rep["find"], rep["with"]) if stem.endswith("-control") else nominal).encode()


def test_driver_controls_and_nominal_come_from_one_read_of_each_source(tmp_path, monkeypatch):
    """The full driver grid with the testbench and the netlist both edited after their first read
    (the D+ load 50 pF -> 55 pF, the netlist replaced): each source is read once, so all 16 decks
    are the first read and every control differs from its nominal deck by its declared load alone."""
    spec, tb, netlist, nominal = driver_sources()
    edited = tb.read_bytes().replace(b"cdp dp 0 50p", b"cdp dp 0 55p")
    assert edited != tb.read_bytes()
    tb_opened = track_opens(monkeypatch, {tb}, edited)
    netlist_opened = track_opens(monkeypatch, {netlist}, b"* edited\n")
    decks, requests = stage(monkeypatch, SIM, tmp_path, "driver-matching-mismatch")
    assert (tb_opened, netlist_opened) == ([tb], [netlist])
    stems = {mm.campaign_stem(r, c["id"], kind) for r in ("match", "xover") for c in spec["corners"]
             for kind in ("nominal", "control")}
    assert len(stems) == 16 and set(decks) == set(requests) == stems
    assert decks == {stem: driver_deck(spec, nominal, stem) for stem in stems}
    assert len(set(decks.values())) == 3  # nominal, the 330 ohm control, the 180 ohm control
    assert all(requests[stem]["netlist"] == f"{stem}.spice" for stem in stems)


def test_a_single_control_stem_is_staged_from_its_nominal_text(tmp_path, monkeypatch):
    """`--only` one control: its nominal text is assembled for it, and only the control is staged."""
    spec, tb, netlist, nominal = driver_sources()
    opened = track_opens(monkeypatch, {tb, netlist})
    decks, requests = stage(monkeypatch, SIM, tmp_path, "driver-matching-mismatch", ["match-tt-control"])
    assert opened == [tb, netlist]
    assert decks == {"match-tt-control": driver_deck(spec, nominal, "match-tt-control")}
    assert set(requests) == {"match-tt-control"}


def test_a_nominal_only_selection_never_builds_the_control(tmp_path, monkeypatch):
    """A control whose replacement no longer matches stops the runs that select it and no other."""
    tb_dir = tmp_path / "sim" / "x-mismatch" / "testbench"
    tb_dir.mkdir(parents=True)
    (tb_dir / "mc.json").write_text(json.dumps(synth_spec()))
    (tb_dir / "t.spice").write_text("* deck without the control's card\n")
    shutil.copy(SIM / "corners.json", tmp_path / "sim" / "corners.json")
    decks, _ = stage(monkeypatch, tmp_path / "sim", tmp_path / "work", "x-mismatch", ["r-tt-nominal"])
    assert decks == {"r-tt-nominal": b"* deck without the control's card\n"}
    with pytest.raises(mm.MismatchError, match="matches 0 times, expected exactly once"):
        mm.run("x-mismatch", "klt", None, 4, False, ["r-tt-control"])


def test_receivers_share_a_nominal_deck_only_with_the_same_ordered_includes(tmp_path, monkeypatch):
    """Two receivers on one testbench whose include lists differ in order alone keep their own decks."""
    spec = synth_spec()
    rcv = spec["receivers"][0]
    spec["receivers"] = [{**rcv, "id": "r", "include": ["a.inc", "b.inc"]},
                         {**rcv, "id": "q", "include": ["b.inc", "a.inc"]}]
    tb_dir = tmp_path / "sim" / "x-mismatch" / "testbench"
    tb_dir.mkdir(parents=True)
    (tb_dir / "mc.json").write_text(json.dumps(spec))
    for name, text in (("t.spice", "* deck\nXR2 a b L=14 mult=1\n"), ("a.inc", "* a\n"), ("b.inc", "* b\n")):
        (tb_dir / name).write_text(text)
    shutil.copy(SIM / "corners.json", tmp_path / "sim" / "corners.json")
    decks, _ = stage(monkeypatch, tmp_path / "sim", tmp_path / "work", "x-mismatch")
    a, b = "\n* ---- included: a.inc ----\n* a\n", "\n* ---- included: b.inc ----\n* b\n"
    for rid, tail in (("r", a + b), ("q", b + a)):
        assert decks[f"{rid}-tt-nominal"] == ("* deck\nXR2 a b L=14 mult=1\n" + tail).encode()
        assert decks[f"{rid}-tt-control"] == ("* deck\nXR2 a b L=60 mult=1\n" + tail).encode()


def test_limits_scale_with_the_corner_supply():
    spec = mm.load_spec(SIM / "diff-receiver-mismatch")
    rcv = spec["receivers"][0]
    tt = mm.resolve_limits(spec, rcv, spec["corners"][0])["measurements"]
    binding = mm.resolve_limits(spec, rcv, spec["corners"][1])["measurements"]
    assert tt["rxd_p200_cm1p65_v"]["min"] == pytest.approx(0.9 * 3.3)
    assert binding["rxd_p200_cm1p65_v"]["min"] == pytest.approx(0.9 * 3.0)
    assert binding["rxd_m200_cm1p65_v"]["max"] == pytest.approx(0.1 * 3.0)
    lim = binding["vth_cm2p50_v"]
    assert (lim["min"], lim["max"], lim["exclusive_min"], lim["exclusive_max"]) == (-0.2, 0.2, True, True)
    assert all(v["target_yield"] == spec["yield"]["target_yield"] for v in binding.values())


DIFF_CAMPAIGN = SIM / "diff-receiver-mismatch/campaigns/20261020-202512-a78d2ac"


def test_recorded_diff_campaign_is_what_the_live_spec_stages(monkeypatch, tmp_path):
    """The recorded differential campaign's four requests and decks are exactly what the live
    mc.json, testbench deck and design netlist stage, so a `--from-work` recovery, which
    byte-compares them (`_check_inputs`), accepts that directory; its two limits files too."""
    decks, requests = stage(monkeypatch, SIM, tmp_path, "diff-receiver-mismatch")
    spec = mm.load_spec(SIM / "diff-receiver-mismatch")
    rcv, = spec["receivers"]
    kinds = ("nominal", "control")
    stems = {mm.campaign_stem(rcv["id"], c["id"], k) for c in spec["corners"] for k in kinds}
    assert set(decks) == set(requests) == stems
    assert {p.name for p in DIFF_CAMPAIGN.glob("*.request.json")} == {f"{s}.request.json" for s in stems}
    assert {p.name for p in DIFF_CAMPAIGN.glob("*.spice")} == {f"{s}.spice" for s in stems}
    for stem in sorted(stems):
        inputs = {f"{stem}.request.json": mm._work_json_bytes(requests[stem]), f"{stem}.spice": decks[stem]}
        assert {name: (DIFF_CAMPAIGN / name).read_bytes() for name in inputs} == inputs
        mm._check_inputs(DIFF_CAMPAIGN, inputs)
    limits = {f"diff-{c['id']}.limits.json": mm._work_json_bytes(mm.resolve_limits(spec, rcv, c))
              for c in spec["corners"]}
    assert {p.name for p in DIFF_CAMPAIGN.glob("*.limits.json")} == set(limits)
    assert {name: (DIFF_CAMPAIGN / name).read_bytes() for name in limits} == limits


# The record signoff/block-manifest.json cites for each driver corner. Their campaign inputs are
# in the artifact store, so the committed evidence of them is the sha256 each manifest pins.
DRIVER_RECORDS = {"tt": "20261115-040553-f76df63", "fs100v36": "20261115-172039-45b6298",
                  "sf40v36": "20261115-064022-f76df63", "fs100v30": "20261115-141134-38bdad2"}


def test_recorded_driver_campaigns_are_what_the_live_spec_stages(monkeypatch, tmp_path):
    """The live mc.json, testbench deck and design netlist stage the 16 requests and 16 decks, and
    resolve the eight limits files, that the four cited driver records pinned; each of the four
    archived this mc.json. A refresh of the campaign's shared probes or of its deck's shared
    stimulus cards (`make_driver_pex_tb.py`) that changed what a request measures or what a deck
    simulates would change one of these hashes."""
    from harness import evidence_store as es
    experiment = "driver-matching-mismatch"
    decks, requests = stage(monkeypatch, SIM, tmp_path, experiment)
    spec, spec_bytes = mm.load_spec_with_bytes(SIM / experiment)
    assert [c["id"] for c in spec["corners"]] == list(DRIVER_RECORDS)
    assert len(decks) == len(requests) == 16
    for corner in spec["corners"]:
        live = {"mc.json": spec_bytes}
        for rcv in spec["receivers"]:
            limits = mm.resolve_limits(spec, rcv, corner)
            live[f"{rcv['id']}-{corner['id']}.limits.json"] = mm._work_json_bytes(limits)
            for kind in ("nominal", "control"):
                stem = mm.campaign_stem(rcv["id"], corner["id"], kind)
                live[f"{stem}.request.json"] = mm._work_json_bytes(requests.pop(stem))
                live[f"{stem}.spice"] = decks.pop(stem)
        manifest = SIM.parent / es.manifest_rel(experiment, DRIVER_RECORDS[corner["id"]])
        pinned = {Path(e["name"]).name: e["sha256"] for e in json.loads(manifest.read_text())["entries"]}
        inputs = ("mc.json", ".request.json", ".spice", ".limits.json")
        assert {name for name in pinned if name.endswith(inputs)} == set(live) and len(live) == 11
        assert {name: sha(data) for name, data in live.items()} == {name: pinned[name] for name in live}
    assert not decks and not requests


def test_a_schematic_load_edit_reaches_all_16_staged_driver_decks(monkeypatch, tmp_path):
    """#2029: the D- load edited in the signal-quality deck (50 pF -> 55 pF) and refreshed by
    `make_driver_pex_tb.py` is the load in all 16 decks the campaign then stages, which differ from
    the live ones by that card alone; the requests do not change. With 50 pF restored and refreshed,
    the staged inputs are the live ones again byte for byte: those whose sha256 the four cited
    records pin (the test above)."""
    experiment = "driver-matching-mismatch"
    sim = tmp_path / "sim"
    for bench in ("driver-signal-quality", "driver-static", "diff-driver-pex", experiment):
        shutil.copytree(SIM / bench / "testbench", sim / bench / "testbench")
    shutil.copytree(SIM.parent / "design/netlist", tmp_path / "design/netlist")
    shutil.copy(SIM / "corners.json", sim / "corners.json")
    monkeypatch.setattr(make_driver_pex_tb, "SIM", sim)
    live = stage(monkeypatch, SIM, tmp_path / "live", experiment)
    source = sim / "driver-signal-quality/testbench/driver_tb.spice"
    committed = source.read_bytes()
    old, new = b"cdm dm 0 50p", b"cdm dm 0 55p"
    assert committed.count(old) == 1 and all(deck.count(old) == 1 for deck in live[0].values())

    source.write_bytes(committed.replace(old, new))
    assert make_driver_pex_tb.main([]) == 0
    decks, requests = stage(monkeypatch, sim, tmp_path / "edited", experiment)
    assert len(decks) == 16 and decks == {stem: deck.replace(old, new) for stem, deck in live[0].items()}
    assert requests == live[1]

    source.write_bytes(committed)
    assert make_driver_pex_tb.main([]) == 0
    assert stage(monkeypatch, sim, tmp_path / "restored", experiment) == live


def test_spec_loader_returns_the_bytes_of_its_one_read(tmp_path, monkeypatch):
    """`load_spec_with_bytes` hands back the parsed spec and the bytes it was parsed from, out of
    one read, decoded as `read_text()` decodes a file (CRLF included): the bytes a run freezes as
    `mc.json`. `load_spec` keeps returning the spec alone, and either refuses a foreign schema."""
    exp = tmp_path / "x-mismatch"
    (exp / "testbench").mkdir(parents=True)
    path = exp / "testbench/mc.json"
    raw = json.dumps(synth_spec(), indent=1).replace("\n", "\r\n").encode() + b"\r\n"
    path.write_bytes(raw)
    assert mm.load_spec(exp) == synth_spec()
    opened = track_opens(monkeypatch, {path}, b'{"schema": "replaced"}')
    assert mm.load_spec_with_bytes(exp) == (synth_spec(), raw)
    assert opened == [path]
    path.write_text('{"schema": "replaced"}')
    with pytest.raises(mm.MismatchError, match="schema is 'replaced'"):
        mm.load_spec(exp)


# ---------------------------------------------------------------- grading


RCV = {"limits": {"vth": {}, "lvl": {}}, "spread_measures": ["vth"],
       "control": {"must_detect": ["vth"]}}
MC = {"n": 400, "n_control": 50, "seed": 7, "vary": "mismatch"}  # `synth_spec`'s, and the counts `ymeas` reports


def ycontrol(**kw):
    """A detected negative control as `klt yield` reports one beside its measurement: the counts
    of its 50 samples (it has no `inconclusive`), `kw` merged in."""
    return {"n": 50, "errored": 0, "failed_unmeasurable": 0, "censored": 0, "verdict": "detected",
            "yield": {"empirical": {"estimate": 0.0}}, **kw}


def ymeas(name, **kw):
    m = {"name": name, "status": "pass", "n": 400, "errored": 0, "failed_unmeasurable": 0, "censored": 0,
         "inconclusive": 0, "limits": {"min": -0.2, "max": 0.2},
         "distribution": {"stddev": 0.004, "mean": -0.07, "min": -0.09, "max": -0.05},
         "yield": {"empirical": {"estimate": 1.0, "confidence_interval": {"low": 0.9908, "high": 1.0}}},
         "sample_size": {"verdict": "sufficient"},
         "negative_control": ycontrol()}
    m.update(kw)
    return m


def test_grade_accepts_a_good_report():
    digest, probs, miscounted = mm.grade(RCV, {"measurements": [ymeas("vth"), ymeas("lvl", negative_control=None)]},
                                         MC)
    assert probs == [] and miscounted == [] and digest["vth"]["negative_control_verdict"] == "detected"


@pytest.mark.parametrize("tamper,needle", [
    ({"status": "fail"}, "yield status"),
    ({"errored": 3}, "errored"),
    ({"failed_unmeasurable": 1}, "failed_unmeasurable"),
    ({"sample_size": {"verdict": "insufficient"}}, "sample_size"),
    ({"negative_control": {"verdict": "not_detected"}}, "negative control"),
    ({"negative_control": None}, "negative control"),
    ({"distribution": {"stddev": 0.0}}, "did not vary"),
])
def test_grade_rejects(tamper, needle):
    _, probs, _ = mm.grade(RCV, {"measurements": [ymeas("vth", **tamper), ymeas("lvl")]}, MC)
    assert any(needle in p for p in probs), probs


def test_grade_rejects_a_missing_measurement():
    _, probs, miscounted = mm.grade(RCV, {"measurements": [ymeas("vth")]}, MC)
    assert any("lvl" in p and "missing" in p for p in probs) and miscounted == []


# ---------------------------------------------------------------- yield sample accounting (#2128)

# the two legs of a measurement: (how a finding names it, the samples MC requests for it)
LEG_REQUESTS = [("nominal", MC["n"]), ("negative-control", MC["n_control"])]
BOTH_LEGS = pytest.mark.parametrize(("leg", "requested"), LEG_REQUESTS, ids=[leg for leg, _ in LEG_REQUESTS])


def leg_counts(leg, **counts):
    """`ymeas("vth")` with `counts` merged into the counts `klt yield` reports for `leg`."""
    if leg == "nominal":
        return ymeas("vth", **counts)
    return ymeas("vth", negative_control=ycontrol(**counts))


def miscount(leg, total, requested, name="vth"):
    return f"{name}: the yield report accounts for {total} {leg} samples, the request asked for {requested}"


@pytest.mark.parametrize("extra", [-1, 1], ids=["one-short", "one-extra"])
@BOTH_LEGS
def test_a_leg_that_does_not_account_for_its_request_is_a_count_finding_alone(leg, requested, extra):
    """One reading of one measurement is missing from a leg, or one too many is in it, and klt
    still judges the leg: status `pass`, a `sufficient` sample size, a detected control. The
    finding names the measurement, the leg and both counts. It is returned apart from the
    criteria, which stay as klt's verdicts leave them, and the digest is the report's own."""
    clean, _, _ = mm.grade(RCV, {"measurements": [ymeas("vth"), ymeas("lvl")]}, MC)
    digest, probs, miscounted = mm.grade(
        RCV, {"measurements": [leg_counts(leg, n=requested + extra), ymeas("lvl")]}, MC)
    assert probs == [] and miscounted == [miscount(leg, requested + extra, requested)]
    assert digest["lvl"] == clean["lvl"] and digest["vth"]["status"] == "pass"
    assert digest["vth"] == {**clean["vth"], "n": (requested + extra) if leg == "nominal" else MC["n"]}


@BOTH_LEGS
def test_samples_left_out_of_a_legs_yield_count_toward_the_samples_it_accounts_for(leg, requested):
    """A leg accounts for the readings its yield is over plus the ones klt left out of it: two
    short with one errored and one censored is every sample requested, and one of them gone
    unreported is a sample short. The nominal leg's left-out samples stay criteria findings."""
    left_out = {"errored": 1, "censored": 1}
    _, probs, miscounted = mm.grade(RCV, {"measurements": [leg_counts(leg, n=requested - 2, **left_out),
                                                           ymeas("lvl")]}, MC)
    assert miscounted == [] and len(probs) == (2 if leg == "nominal" else 0)
    _, _, miscounted = mm.grade(RCV, {"measurements": [leg_counts(leg, n=requested - 2, errored=1),
                                                       ymeas("lvl")]}, MC)
    assert miscounted == [miscount(leg, requested - 1, requested)]


def test_every_measurement_and_leg_is_counted_against_its_own_request():
    """Both legs of both measurements off at once: four findings, in measurement order, the
    nominal leg held to `n` and the control to `n_control`."""
    yld = {"measurements": [ymeas("vth", n=399, negative_control=ycontrol(n=51)),
                            ymeas("lvl", n=401, negative_control=ycontrol(n=49))]}
    assert mm.grade(RCV, yld, MC)[2] == [
        miscount("nominal", 399, 400), miscount("negative-control", 51, 50),
        miscount("nominal", 401, 400, "lvl"), miscount("negative-control", 49, 50, "lvl")]
    swapped = {"n": 50, "n_control": 400}
    assert mm.grade(RCV, {"measurements": [ymeas("vth", n=50, negative_control=ycontrol(n=400)),
                                           ymeas("lvl", n=50, negative_control=ycontrol(n=400))]}, swapped)[2] == []


NOT_APPLICABLE = {"verdict": "not_applicable", "reason": "one-sided defect: the skew cannot degrade this measurement"}


@pytest.mark.parametrize("measurement", [
    pytest.param(ymeas("lvl", negative_control=None), id="no-control"),
    pytest.param(ymeas("lvl", negative_control=NOT_APPLICABLE), id="control-not-applicable"),
    pytest.param(ymeas("lvl", negative_control=ycontrol(n=None)), id="control-n-null"),
    pytest.param(ymeas("lvl", n=None), id="nominal-n-null"),
    pytest.param({k: v for k, v in ymeas("lvl").items() if k != "n"}, id="nominal-n-missing"),
])
def test_a_leg_that_reports_no_n_is_not_counted(measurement):
    """A leg without an `n` (a control klt marks `not_applicable` carries a verdict and a reason
    only) has no total to compare, as in the lint's accounting before it moved here (#1432). The
    other leg of the same measurement is still counted."""
    assert mm.grade(RCV, {"measurements": [ymeas("vth"), measurement]}, MC)[2] == []
    if measurement.get("n") is None:  # the nominal leg is the one without a count
        short, finding = {"negative_control": ycontrol(n=49)}, miscount("negative-control", 49, 50, "lvl")
    else:
        short, finding = {"n": 399}, miscount("nominal", 399, 400, "lvl")
    assert mm.grade(RCV, {"measurements": [ymeas("vth"), {**measurement, **short}]}, MC)[2] == [finding]


@BOTH_LEGS
def test_a_left_out_count_that_is_null_or_missing_adds_nothing(leg, requested):
    """`null` and absent left-out counts are zero samples (#1432): the control leg never reports
    `inconclusive`, and a leg whose `n` is the request accounts for it without the others."""
    nulls = leg_counts(leg, errored=None, failed_unmeasurable=None, censored=None, inconclusive=None)
    bare = nulls if leg == "nominal" else ymeas("vth", negative_control={"n": requested, "verdict": "detected"})
    for measurement in (nulls, bare):
        assert mm.grade(RCV, {"measurements": [measurement, ymeas("lvl")]}, MC)[2] == []
    assert mm.accounting_problems("vth", leg, {"n": requested - 1}, requested) == [
        miscount(leg, requested - 1, requested)]


def test_a_spec_that_requests_no_count_for_a_leg_leaves_every_count_a_finding():
    """A `monte_carlo` block without `n_control` requests no control samples: the 50 the control
    accounts for are a finding, not an error and not a pass."""
    assert mm.grade(RCV, {"measurements": [ymeas("vth"), ymeas("lvl", negative_control=None)]}, {"n": 400})[2] == [
        miscount("negative-control", 50, None)]


COMMITTED_YIELDS = sorted(SIM.glob("*/campaigns/*/*.yield.json"))


def test_the_committed_yield_reports_account_for_the_samples_their_specs_request():
    """The shared accounting on every `klt yield` report committed before the artifact store, each
    against the `mc.json` frozen beside it: every measurement's nominal leg accounts for `n`
    samples and every control for `n_control`, the digest is the one `evidence.json` recorded,
    and a reading taken from either leg of the first measurement is that leg's finding alone."""
    assert len(COMMITTED_YIELDS) == 6
    for path in COMMITTED_YIELDS:
        spec = json.loads((path.parent / "mc.json").read_text())
        manifest = json.loads((path.parent / "evidence.json").read_text())
        row, = (y for y in manifest["yields"] if y["yield"] == path.name)
        rcv, = (r for r in spec["receivers"] if r["id"] == row["receiver"])
        mc = spec["monte_carlo"]
        yld = json.loads(path.read_text())
        digest, probs, miscounted = mm.grade(rcv, yld, mc)
        assert (digest, probs, miscounted) == (row["measurements"], [], [])
        first = yld["measurements"][0]
        assert first["n"] == mc["n"] and first["negative_control"]["n"] == mc["n_control"]
        first["n"] -= 1
        assert mm.grade(rcv, yld, mc)[2] == [miscount("nominal", mc["n"] - 1, mc["n"], first["name"])]
        first["n"] += 1
        first["negative_control"]["n"] -= 1
        assert mm.grade(rcv, yld, mc)[1:] == ([], [miscount("negative-control", mc["n_control"] - 1,
                                                            mc["n_control"], first["name"])])


def test_pdk_problems_demand_staged_pinned_models():
    pdk = {"open_pdks_commit": PINS["open_pdks_commit"], "lib_sha256": PINS["lib_sha256"]}
    good = {"models_staged": True, "provenance_pdk_version": f"open_pdks {pdk['open_pdks_commit']}",
            "models_lib_sha256": pdk["lib_sha256"], "job_ids": ["klt-sim-1"], "worker_image_pdk_stamps": ["open_pdks old"]}
    assert mm.pdk_problems("s", good, pdk) == []
    assert any("models_staged" in p for p in mm.pdk_problems("s", {**good, "models_staged": False}, pdk))
    assert any("provenance" in p for p in mm.pdk_problems("s", {**good, "provenance_pdk_version": "open_pdks c6d73a3"}, pdk))
    assert any("sha256" in p for p in mm.pdk_problems("s", {**good, "models_lib_sha256": "0" * 64}, pdk))
    assert any("job id" in p for p in mm.pdk_problems("s", {**good, "job_ids": []}, pdk))


def shard(job, staged=True):
    """One host's entry in a klt report: its job, what it ran on and whether it staged the models."""
    return {"job_id": job, "instance_type": "c7i", "lifecycle": "spot",
            "worker_environment": {"pdk": {"models_staged": staged, "stamp_text": "open_pdks old"}}}


def sharded_report(*fleet):
    """A klt report over the pinned PDK whose `environment.remote.fleet` is `fleet`."""
    return {"environment": {"models_lib_sha256": PINS["lib_sha256"], "remote": {"fleet": list(fleet)}},
            "provenance": {"pdk": {"version": f"open_pdks {PINS['open_pdks_commit']}"}}}


def test_exec_pdk_reads_every_shard_of_a_sharded_report():
    base = sharded_report(shard("a"), shard("b"))
    ex = mm.exec_pdk(base)
    assert ex["job_ids"] == ["a", "b"] and ex["models_staged"] is True
    assert mm.pdk_problems("s", ex, PINS) == []
    base["environment"]["remote"]["fleet"][1] = shard("b", False)
    assert mm.exec_pdk(base)["models_staged"] is False


JOB_ID_FINDING = "s: the report does not carry a batch job id for every host"


def staging_finding(staged):
    return (f"s: models_staged is {staged!r}; the fleet image's PDK (['open_pdks old']) would have run, "
            "not the pinned one")


@pytest.mark.parametrize("position", range(4))
def test_a_fleet_entry_that_is_not_an_object_is_a_host_that_staged_nothing(position):
    """One of four hosts replaced with `null`: the three that are left do not stand in for it.
    The report shows neither the pinned models on every host nor an id for every host (#2093)."""
    report = sharded_report(*(shard(job) for job in "abcd"))
    report["environment"]["remote"]["fleet"][position] = None
    ex = mm.exec_pdk(report)
    assert ex["models_staged"] is False and ex["job_ids"] == []
    assert (ex["worker_image_pdk_stamps"], ex["instance_types"], ex["lifecycles"]) == (["open_pdks old"], ["c7i"], ["spot"])
    assert mm.pdk_problems("s", ex, PINS) == [staging_finding(False), JOB_ID_FINDING]


@pytest.mark.parametrize("position", range(4))
def test_a_host_without_a_job_id_leaves_the_report_without_job_ids(position):
    """One of four hosts lost only its `job_id`: every host staged the models, but the other
    three ids are not the report's job ids, as they are not for a corner report (#1917, #2093)."""
    report = sharded_report(*(shard(job) for job in "abcd"))
    del report["environment"]["remote"]["fleet"][position]["job_id"]
    ex = mm.exec_pdk(report)
    assert ex["models_staged"] is True and ex["job_ids"] == []
    assert mm.pdk_problems("s", ex, PINS) == [JOB_ID_FINDING]


@pytest.mark.parametrize("remote", [None, "klt-sim-a", {"fleet": []}, {"fleet": [], **shard("a")}],
                         ids=["no-remote", "not-an-object", "empty-fleet", "empty-fleet-beside-a-job"])
def test_a_report_that_names_no_host_staged_nothing(remote):
    """No host is not "every host staged": with nothing to check, `models_staged` is False."""
    report = sharded_report()
    report["environment"]["remote"] = remote
    ex = mm.exec_pdk(report)
    assert ex["models_staged"] is False and ex["job_ids"] == []
    assert mm.pdk_problems("s", ex, PINS) == [
        "s: models_staged is False; the fleet image's PDK ([]) would have run, not the pinned one", JOB_ID_FINDING]


def test_exec_pdk_of_a_one_job_report_is_that_job():
    report = sharded_report()
    report["environment"]["remote"] = shard("klt-sim-a")
    assert mm.exec_pdk(report) == {
        "provenance_pdk_version": f"open_pdks {PINS['open_pdks_commit']}", "models_lib_sha256": PINS["lib_sha256"],
        "models_staged": True, "worker_image_pdk_stamps": ["open_pdks old"], "job_ids": ["klt-sim-a"],
        "instance_types": ["c7i"], "lifecycles": ["spot"]}


# ---------------------------------------------------------------- job ids beside the envelope (#2120)

def differing_jobs(reported, named):
    return f"s: the report's hosts carry batch job ids {reported!r}, the batch envelope names {named!r}"


@pytest.mark.parametrize("position", range(4))
def test_a_host_deleted_from_a_report_shows_only_beside_the_envelopes_job_ids(position):
    """One of four hosts deleted whole: the three left staged the models and each carries an id,
    so nothing the report says about itself is wrong. Only the four jobs the batch envelope
    names show that one is missing."""
    report = sharded_report(*(shard(job) for job in "abcd"))
    del report["environment"]["remote"]["fleet"][position]
    ex = mm.exec_pdk(report)
    left = [job for job in "abcd" if job != "abcd"[position]]
    assert ex["models_staged"] is True and ex["job_ids"] == left
    assert mm.pdk_problems("s", ex, PINS) == []
    assert mm.job_id_problems("s", ex, left) == []
    assert mm.job_id_problems("s", ex, list("abcd")) == [differing_jobs(left, list("abcd"))]


@pytest.mark.parametrize("named", [["a"], ["a", "b", "c"], ["b", "a"], ["a", "x"], [], None],
                         ids=["a-job-fewer", "a-job-more", "another-order", "another-job", "no-job", "no-list"])
def test_a_reports_job_ids_are_the_envelopes_in_order_or_a_finding(named):
    ex = mm.exec_pdk(sharded_report(shard("a"), shard("b")))
    assert mm.job_id_problems("s", ex, ["a", "b"]) == []
    assert mm.job_id_problems("s", ex, named) == [differing_jobs(["a", "b"], named)]


@pytest.mark.parametrize("edit", [lambda fleet: fleet.__setitem__(3, None), lambda fleet: fleet[3].pop("job_id"),
                                  lambda fleet: fleet.clear()],
                         ids=["host-null", "host-without-job-id", "no-host"])
def test_a_report_without_a_job_id_list_is_one_finding_not_two(edit):
    """`pdk_problems` already reports a report that carries no id for every host (#2093); the
    comparison with the envelope does not say it again."""
    report = sharded_report(*(shard(job) for job in "abcd"))
    edit(report["environment"]["remote"]["fleet"])
    ex = mm.exec_pdk(report)
    assert ex["job_ids"] == [] and JOB_ID_FINDING in mm.pdk_problems("s", ex, PINS)
    assert mm.job_id_problems("s", ex, list("abcd")) == []


# ---------------------------------------------------------------- sample count (#2102)


def sampled(n, **row):
    """`n` simulated Monte Carlo rows of a klt report, `row` merged into each."""
    return [{"status": "pass", "monte_carlo": {"sample_index": i}, **row} for i in range(n)]


NOT_SIMULATED = ("s: not every sample simulated (a lost, interrupted or errored sample); "
                 "the report is kept as the evidence of that")


def test_a_report_holds_the_samples_its_request_asked_for_or_states_both_counts():
    assert mm.sample_count_problems("s", {"corners": sampled(3)}, 3) == []
    for drawn in (2, 4):
        assert mm.sample_count_problems("s", {"corners": sampled(drawn)}, 3) == [
            f"s: report has {drawn} Monte Carlo samples, request asked for 3"]


def test_only_rows_carrying_monte_carlo_data_are_samples():
    """A row without Monte Carlo data is not a draw, whatever its status, and a report without
    rows holds none."""
    unmarked = [{"status": "pass"}, {"status": "pass", "monte_carlo": None}, {"status": "pass", "monte_carlo": {}},
                "row"]
    assert mm.sample_count_problems("s", {"corners": sampled(2) + unmarked}, 2) == []
    assert mm.sample_count_problems("s", {"corners": unmarked}, 4) == [
        "s: report has 0 Monte Carlo samples, request asked for 4"]
    for report in ({}, {"corners": None}, {"corners": []}):
        assert mm.sample_problems("s", report, 1) == ["s: report has 0 Monte Carlo samples, request asked for 1"]


def test_a_failing_sample_simulated_and_an_errored_one_did_not():
    """`pass` and `fail` both mean the sample simulated. Any other status is a finding of its own,
    stated after the count when both apply."""
    assert mm.sample_problems("s", {"corners": sampled(2) + sampled(1, status="fail")}, 3) == []
    for status in ("error", "lost", None):
        assert mm.sample_problems("s", {"corners": sampled(2) + sampled(1, status=status)}, 3) == [NOT_SIMULATED]
    assert mm.sample_problems("s", {"corners": sampled(3) + ["row"]}, 3) == [NOT_SIMULATED]
    assert mm.sample_problems("s", {"corners": sampled(1) + sampled(1, status="error")}, 3) == [
        "s: report has 2 Monte Carlo samples, request asked for 3", NOT_SIMULATED]


def test_report_bytes_are_complete_only_as_the_requested_simulated_samples():
    full = json.dumps({"corners": sampled(3)}).encode()
    assert mm._complete(full, 3) and not mm._complete(full, 2) and not mm._complete(full, 4)
    assert mm._complete(json.dumps({"corners": sampled(2) + sampled(1, status="fail")}).encode(), 3)
    assert not mm._complete(json.dumps({"corners": sampled(2) + sampled(1, status="error")}).encode(), 3)
    assert not mm._complete(b'{"corners": [', 3)


COMMITTED_REPORTS = sorted(SIM.glob(f"*/campaigns/*/*{mm.REPORT_SUFFIX}"))


def test_the_committed_campaign_reports_hold_the_samples_their_requests_asked_for():
    """The runner's completeness rule on every raw klt report committed before the artifact store
    (sharded 400-sample nominal campaigns and one-job 50-sample controls): each is the samples
    its own archived request asks for, every one simulated, and is a count finding once its last
    sample is removed."""
    assert len(COMMITTED_REPORTS) == 12
    for path in COMMITTED_REPORTS:
        stem = path.name.removesuffix(mm.REPORT_SUFFIX)
        asked = json.loads((path.parent / f"{stem}{mm.REQUEST_SUFFIX}").read_text())["monte_carlo"]["n"]
        raw = path.read_bytes()
        report = json.loads(raw)
        assert mm.sample_problems(stem, report, asked) == [] and mm._complete(raw, asked)
        del report["corners"][-1]
        assert mm.sample_problems(stem, report, asked) == [
            f"{stem}: report has {asked - 1} Monte Carlo samples, request asked for {asked}"]
        assert not mm._complete(json.dumps(report).encode(), asked)


# ---------------------------------------------------------------- lint on a synthetic record

RID = "20261020-120000-abcdef0"


def synth_spec():
    return {
        "schema": mm.SCHEMA, "experiment": "x-mismatch", "claim": "c", "spec_rows": ["r"],
        "corners": [{"id": "tt", "process": "tt_mm", "temperature_c": 27.0, "supply_v": 3.3, "basis": "b"}],
        "monte_carlo": {"n": 400, "n_control": 50, "seed": 7, "vary": "mismatch"},
        "yield": {"confidence": 0.95, "target_ci_halfwidth": 0.01, "target_yield": 0.99,
                  "sample_size_justification": "j"},
        "batch": {"capacity_wait_s": 900},
        "receivers": [{
            "id": "r", "netlist": "t.spice", "include": [],
            "analysis": {"kind": "dc", "args": "vin 0 3 0.001"},
            "measure": {"vth": {"spice": ".meas dc vth WHEN v(o)=v(h) RISE=1"},
                        "lvl": {"spice": ".meas dc lvl FIND v(o) AT=1"}},
            "limits": {"vth": {"min": 0.8, "max": 2.0, "exclusive_min": True, "exclusive_max": True},
                       "lvl": {"min_frac_vdd": 0.9}},
            "spread_measures": ["vth"],
            "control": {"description": "skew", "must_detect": ["vth"],
                        "replace": [{"find": "L=14 ", "with": "L=60 "}]}}],
        "record": {"netlist_provenance": "p", "statistical_convention": "s", "method": ["m"], "footer": "f"},
    }


def build_tree(tmp_path, tweak=None):
    """A minimal, self-consistent PASS record under tmp_path/sim/x-mismatch."""
    spec = synth_spec()
    exp = tmp_path / "sim" / "x-mismatch"
    (exp / "testbench").mkdir(parents=True)
    cdir = exp / "campaigns" / RID
    cdir.mkdir(parents=True)
    (exp / "records").mkdir()
    (exp / "testbench/mc.json").write_text(json.dumps(spec))
    rcv, corner = spec["receivers"][0], spec["corners"][0]
    pdk = {"name": mx.PDK_NAME, "open_pdks_commit": PINS["open_pdks_commit"], "lib_sha256": PINS["lib_sha256"],
           "lib": mx.NGSPICE_LIB}
    nominal = "* deck\nXR2 a b L=14 mult=1\n"
    files = {"mc.json": json.dumps(spec).encode(), "klt-stderr.txt": b"", "klt-batch-set.json": b"{}"}
    campaigns, reports = [], {}
    for kind in ("nominal", "control"):
        stem = mm.campaign_stem("r", "tt", kind)
        body = nominal if kind == "nominal" else nominal.replace("L=14 ", "L=60 ")
        request = mm.build_request(spec, rcv, corner, kind == "control", f"{stem}.spice")
        n = request["monte_carlo"]["n"]
        report = {"environment": {"netlist_sha256": sha(body.encode()), "monte_carlo": {"seed": 7},
                                  "models_lib_sha256": pdk["lib_sha256"],
                                  "remote": {"job_id": f"klt-sim-{kind}", "instance_type": "c7i", "lifecycle": "spot",
                                             "worker_environment": {"pdk": {"models_staged": True,
                                                                            "stamp_text": "open_pdks old"}}}},
                  "provenance": {"pdk": {"version": f"open_pdks {pdk['open_pdks_commit']}"}},
                  "corners": [{"monte_carlo": {"sample_index": i}} for i in range(n)]}
        rb = json.dumps(report).encode()
        reports[kind] = rb
        files.update({f"{stem}.spice": body.encode(), f"{stem}.request.json": (json.dumps(request, indent=2) + "\n").encode(),
                      f"{stem}.report.json": rb})
        campaigns.append({"receiver": "r", "corner": "tt", "kind": kind, "stem": stem, "job_ids": [f"klt-sim-{kind}"],
                          "report": True, "exec_pdk": mm.exec_pdk(report)})
    limits = mm.resolve_limits(spec, rcv, corner)
    samples = {"derivation": {"nominal": {"content_hash": f"sha256:{sha(reports['nominal'])}"},
                              "negative_control": {"content_hash": f"sha256:{sha(reports['control'])}"}}}
    yld = {"status": "pass", "measurements": [ymeas("vth", n=400), ymeas("lvl", n=400, negative_control=None)]}
    if tweak:
        tweak(spec, files, samples, yld)
    digest, _, _ = mm.grade(rcv, yld, spec["monte_carlo"])
    files.update({"r-tt.samples.json": json.dumps(samples).encode(), "r-tt.limits.json": json.dumps(limits).encode(),
                  "r-tt.yield.json": json.dumps(yld).encode()})
    manifest = {"schema": mm.EVIDENCE_SCHEMA, "record_id": RID, "experiment": "x-mismatch", "status": "PASS",
                "problems": [], "pdk": pdk, "monte_carlo": spec["monte_carlo"], "corners": spec["corners"],
                "campaigns": campaigns,
                "yields": [{"receiver": "r", "corner": "tt", "yield_status": yld["status"], "samples": "r-tt.samples.json",
                            "limits": "r-tt.limits.json", "yield": "r-tt.yield.json", "measurements": digest}]}
    write_tree(exp, cdir, files, manifest)
    return exp


def write_tree(exp, cdir, files, manifest):
    for n, d in files.items():
        (cdir / n).write_bytes(d)
    manifest["files"] = {n: sha(d) for n, d in sorted(files.items())}
    mbytes = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (cdir / "evidence.json").write_bytes(mbytes)
    (exp / "records" / f"{RID}.md").write_text("\n".join([
        f"# x-mismatch -- {RID}", "", f"- **Record ID**: {RID}", f"- **Status**: {manifest['status']}", "- **Claim**: c",
        "- **Netlist provenance**: p", "- **Corners run**: tt: tt_mm / 27 C / 3.3 V (covers all 1 corner(s) "
        "mc.json declares; each corner a separate Monte Carlo population)", "- **Statistical convention**: s",
        "- **Monte Carlo**: seed 7", "- **Result**: r",
        f"- **Links**: sim/x-mismatch/campaigns/{RID}/ (evidence.json sha256 `{sha(mbytes)}`)",
        "- **Timestamp / author**: t / a", "- **Supersedes**: (none)", ""]))


def lint(exp):
    return ml.lint_experiment(exp)


def test_a_consistent_record_passes_with_one_read_per_campaign_file(tmp_path, monkeypatch):
    exp = build_tree(tmp_path)
    campaign_files = {path for path in (exp / "campaigns" / RID).iterdir() if path.is_file()}
    opened = track_opens(monkeypatch, campaign_files)
    assert lint(exp) == []
    assert Counter(opened) == Counter(campaign_files)


def test_pass_record_with_failing_yield_is_rejected(tmp_path):
    def tw(spec, files, samples, yld):
        yld["status"] = "fail"
        yld["measurements"][0]["status"] = "fail"
    assert any("PASS record has a failing criterion" in p for p in lint(build_tree(tmp_path, tw)))


def test_undetected_negative_control_is_rejected(tmp_path):
    def tw(spec, files, samples, yld):
        yld["measurements"][0]["negative_control"] = {"verdict": "not_detected", "yield": {"empirical": {"estimate": 1.0}}}
    assert any("negative control" in p for p in lint(build_tree(tmp_path, tw)))


def test_control_deck_must_be_nominal_plus_declared_skew(tmp_path):
    def tw(spec, files, samples, yld):
        stem = mm.campaign_stem("r", "tt", "control")
        body = b"* deck\nXR2 a b L=99 mult=1\n"
        files[f"{stem}.spice"] = body
        rep = json.loads(files[f"{stem}.report.json"])
        rep["environment"]["netlist_sha256"] = sha(body)
        rb = json.dumps(rep).encode()
        files[f"{stem}.report.json"] = rb
        samples["derivation"]["negative_control"]["content_hash"] = f"sha256:{sha(rb)}"
    assert any("control deck is not the nominal deck plus the declared skew" in p for p in lint(build_tree(tmp_path, tw)))


# ---- one control-deck transformation for the runner and the lint (#1050) ------------------------

NOMINAL = "* deck\nXR2 a b L=14 mult=1\n"


def receiver(*replace):
    return {"id": "r", "control": {"replace": list(replace)}}


def test_control_replacements_are_applied_in_order_to_the_deck_as_it_stands():
    """Each replacement is matched on the deck the ones before it left, so a later one may find
    text the nominal deck lacks; in the other order there is nothing for it to match."""
    order = ({"find": "L=14 mult", "with": "L=60 mult"}, {"find": "L=60 mult=1", "with": "L=14 mult=2"})
    assert mm.apply_control_replacements(receiver(*order), NOMINAL) == "* deck\nXR2 a b L=14 mult=2\n"
    with pytest.raises(mm.ControlReplacementError) as err:
        mm.apply_control_replacements(receiver(*reversed(order)), NOMINAL)
    assert (err.value.find, err.value.count) == ("L=60 mult=1", 0)


@pytest.mark.parametrize("deck, count", [
    ("* deck\nXR2 a b L=15 mult=1\n", 0),
    ("* deck\nXR2 a b L=14 mult=1\n* L=14 again\n", 2),
])
def test_a_control_replacement_not_matched_exactly_once_names_itself_and_its_count(deck, count):
    """Zero or several matches raise the runner's error (`run_mismatch.py` reports a MismatchError)
    carrying the offending replacement, which the lint's own finding names."""
    with pytest.raises(mm.MismatchError, match="matches .* times, expected exactly once") as err:
        mm.apply_control_replacements(receiver({"find": "L=14 ", "with": "L=60 "}), deck)
    assert (err.value.find, err.value.count) == ("L=14 ", count)


def frozen_replacements(*replace):
    """A tweak making the frozen mc.json declare these control replacements; the decks stay as built."""
    def tw(spec, files, samples, yld):
        spec["receivers"][0]["control"]["replace"] = list(replace)
        files["mc.json"] = json.dumps(spec).encode()
    return tw


@pytest.mark.parametrize("replace, finding", [
    ([{"find": "L=99 ", "with": "L=60 "}], "nominal deck does not contain control replacement 'L=99 ' once"),
    ([{"find": " ", "with": "-"}], "nominal deck does not contain control replacement ' ' once"),
    ([{"find": "L=14 ", "with": "L=61 "}], "control deck is not the nominal deck plus the declared skew"),
    ([{"find": "L=14 mult", "with": "L=60 mult"}, {"find": "L=60 mult=1", "with": "L=14 mult=2"}],
     "control deck is not the nominal deck plus the declared skew"),
])
def test_the_lint_reports_a_rejected_replacement_and_a_different_control_deck_as_their_own_findings(
        tmp_path, replace, finding):
    """A frozen replacement the archived nominal deck does not contain once, and a valid
    transformation that does not give the archived control deck, are each the one finding of the
    record; the second is reached only through the replacements in their declared order."""
    assert lint(build_tree(tmp_path, frozen_replacements(*replace))) == [f"{RID}: r-tt: {finding}"]


def test_the_lint_compares_the_control_deck_through_the_runners_transformation(tmp_path, monkeypatch):
    """The lint has no transformation of its own: the shared helper is handed the frozen receiver
    configuration and the archived nominal text, once per (receiver, corner) with both decks."""
    exp = build_tree(tmp_path)
    calls, real = [], mm.apply_control_replacements

    def spy(rcv, text):
        calls.append((rcv, text))
        return real(rcv, text)
    monkeypatch.setattr(mm, "apply_control_replacements", spy)
    assert lint(exp) == []
    assert calls == [(synth_spec()["receivers"][0], NOMINAL)]


def test_sample_set_must_pin_the_committed_reports(tmp_path):
    def tw(spec, files, samples, yld):
        samples["derivation"]["nominal"]["content_hash"] = "sha256:" + "0" * 64
    assert any("nominal hash does not pin" in p for p in lint(build_tree(tmp_path, tw)))


def test_retired_pdk_pin_is_rejected_for_a_new_record(tmp_path):
    exp = build_tree(tmp_path)
    cdir = exp / "campaigns" / RID
    m = json.loads((cdir / "evidence.json").read_text())
    m["pdk"]["open_pdks_commit"] = json.loads((SIM / "pdk-pins.json").read_text())["retired"][0]["open_pdks_commit"]
    files = {p.name: p.read_bytes() for p in cdir.iterdir() if p.name != "evidence.json"}
    write_tree(exp, cdir, files, m)
    assert any("retired" in p for p in lint(exp))


def test_unstaged_models_are_rejected(tmp_path):
    def tw(spec, files, samples, yld):
        stem = mm.campaign_stem("r", "tt", "nominal")
        rep = json.loads(files[f"{stem}.report.json"])
        rep["environment"]["remote"]["worker_environment"]["pdk"]["models_staged"] = False
        files[f"{stem}.report.json"] = json.dumps(rep).encode()
        samples["derivation"]["nominal"]["content_hash"] = f"sha256:{sha(files[f'{stem}.report.json'])}"
    probs = lint(build_tree(tmp_path, tw))
    assert any("models_staged" in p for p in probs)


def test_edited_evidence_file_is_rejected(tmp_path):
    exp = build_tree(tmp_path)
    p = exp / "campaigns" / RID / "r-tt.yield.json"
    p.write_bytes(p.read_bytes() + b" ")
    assert any("sha256 mismatch" in x for x in lint(exp))


def test_sample_count_must_match_the_request(tmp_path):
    def tw(spec, files, samples, yld):
        stem = mm.campaign_stem("r", "tt", "nominal")
        rep = json.loads(files[f"{stem}.report.json"])
        rep["corners"] = rep["corners"][:10]
        files[f"{stem}.report.json"] = json.dumps(rep).encode()
        samples["derivation"]["nominal"]["content_hash"] = f"sha256:{sha(files[f'{stem}.report.json'])}"
    assert lint(build_tree(tmp_path, tw)) == [
        f"{RID}: r-tt-nominal: report has 10 Monte Carlo samples, request asked for 400"]


def test_the_lint_counts_samples_through_the_runners_rule(tmp_path, monkeypatch):
    """The lint has no count of its own: the shared helper is handed each campaign's decoded
    report and the `monte_carlo.n` of its archived request, and its findings are the lint's."""
    exp = build_tree(tmp_path)
    calls = []

    def spy(stem, report, requested):
        calls.append((stem, len(report["corners"]), requested))
        return [f"{stem}: counted"]
    monkeypatch.setattr(mm, "sample_count_problems", spy)
    assert lint(exp) == [f"{RID}: r-tt-{kind}: counted" for kind in ("nominal", "control")]
    assert calls == [("r-tt-nominal", 400, 400), ("r-tt-control", 50, 50)]


def miscounted_leg(leg, total):
    """A `build_tree` tweak: the first measurement's `leg` accounts for `total` samples."""
    def tw(spec, files, samples, yld):
        counts = yld["measurements"][0] if leg == "nominal" else yld["measurements"][0]["negative_control"]
        counts["n"] = total
    return tw


@pytest.mark.parametrize("extra", [-1, 1], ids=["one-short", "one-extra"])
@BOTH_LEGS
def test_a_committed_yield_report_with_a_miscounted_leg_is_a_structural_error(tmp_path, leg, requested, extra):
    """A PASS record whose yield report accounts for a sample too few, or one too many, in either
    leg of a measurement, its digest recorded as the report has it: the lint names the yield
    file, the measurement, the leg and both counts, as an error with the evidence rather than a
    criterion the record failed. The nominal leg was the lint's own count; the control had none."""
    exp = build_tree(tmp_path, miscounted_leg(leg, requested + extra))
    assert lint(exp) == [f"{RID}: r-tt.yield.json: {miscount(leg, requested + extra, requested)}"]


def test_a_fail_record_is_not_excused_a_miscounted_leg(tmp_path):
    """The count is not a criterion a FAIL record can state: a FAIL record over the same
    miscounted report keeps the structural finding, beside the criteria that all re-derive."""
    exp = build_tree(tmp_path, miscounted_leg("negative-control", 49))
    cdir = exp / "campaigns" / RID
    manifest = json.loads((cdir / "evidence.json").read_text())
    files = {name: (cdir / name).read_bytes() for name in manifest.pop("files")}
    manifest.update(status="FAIL", problems=[f"r-tt: {miscount('negative-control', 49, 50)}"])
    write_tree(exp, cdir, files, manifest)
    assert lint(exp) == [f"{RID}: r-tt.yield.json: {miscount('negative-control', 49, 50)}",
                         f"{RID}: FAIL record, but every criterion re-derives as met"]


def test_the_lint_accounts_for_yield_samples_through_the_runners_rule(tmp_path, monkeypatch):
    """The lint has no accounting of its own: the shared helper is handed both legs of every
    graded measurement with the count the frozen `mc.json` requests for each (a measurement
    without a control hands over no counts), and its findings are the lint's."""
    exp = build_tree(tmp_path)
    calls = []

    def spy(name, leg, counts, requested):
        calls.append((name, leg, counts.get("n"), requested))
        return [f"{name}: {leg} counted"]
    monkeypatch.setattr(mm, "accounting_problems", spy)
    assert lint(exp) == [f"{RID}: r-tt.yield.json: {name}: {leg} counted"
                         for name in ("vth", "lvl") for leg in ("nominal", "negative-control")]
    assert calls == [("vth", "nominal", 400, 400), ("vth", "negative-control", 50, 50),
                     ("lvl", "nominal", 400, 400), ("lvl", "negative-control", None, 50)]


FLEET = [f"klt-sim-nominal-{host}" for host in range(4)]


def sharded_record(tmp_path, removed=None, status="PASS", problems=()):
    """`build_tree`'s record with its nominal campaign run on four hosts, as klt reports a sharded
    run, and `evidence.json` keeping the four job ids the batch envelope named. `removed` is the
    position of a host deleted whole from the report; the file hashes, the sample set's pin and
    `evidence.json`'s `exec_pdk` all describe the report as it then stands. The record states
    `status` and `problems`."""
    stem = mm.campaign_stem("r", "tt", "nominal")
    report = {}

    def tw(spec, files, samples, yld):
        report.update(json.loads(files[f"{stem}.report.json"]))
        fleet = [{**report["environment"]["remote"], "job_id": job} for job in FLEET]
        if removed is not None:
            del fleet[removed]
        report["environment"]["remote"] = {"fleet": fleet, "max_concurrent_jobs": 2}
        files[f"{stem}.report.json"] = json.dumps(report).encode()
        samples["derivation"]["nominal"]["content_hash"] = f"sha256:{sha(files[f'{stem}.report.json'])}"

    exp = build_tree(tmp_path, tw)
    cdir = exp / "campaigns" / RID
    m = json.loads((cdir / "evidence.json").read_text())
    next(c for c in m["campaigns"] if c["stem"] == stem).update(job_ids=FLEET, exec_pdk=mm.exec_pdk(report))
    m.update(status=status, problems=list(problems))
    files = {p.name: p.read_bytes() for p in cdir.iterdir() if p.name != "evidence.json"}
    write_tree(exp, cdir, files, m)
    return exp


def host_missing(removed):
    """The finding on the nominal campaign when the host at `removed` is not in its report."""
    left = [job for job in FLEET if job != FLEET[removed]]
    return f"r-tt-nominal: the report's hosts carry batch job ids {left!r}, the batch envelope names {FLEET!r}"


def test_a_sharded_record_whose_report_lists_every_job_evidence_json_names_passes(tmp_path):
    assert lint(sharded_record(tmp_path)) == []


@pytest.mark.parametrize("removed", range(4))
def test_a_pass_record_whose_report_lacks_a_host_evidence_json_names_is_rejected(tmp_path, removed):
    """The report is otherwise a PASS: its three hosts staged the pinned models and carry ids, and
    `evidence.json` agrees with it. The fourth job `evidence.json` names is what fails it (#2120)."""
    assert lint(sharded_record(tmp_path, removed)) == [
        f"{RID}: a PASS record has a failing criterion: {host_missing(removed)}",
        f"{RID}: evidence.json problems disagree with the re-derived list"]


@pytest.mark.parametrize("removed", range(4))
def test_a_fail_record_for_a_report_that_lacks_a_host_passes_the_lint(tmp_path, removed):
    """The record the runner writes for such a report: a failing criterion the lint re-derives,
    not a structural problem, which a FAIL record would be rejected for as well."""
    assert lint(sharded_record(tmp_path, removed, "FAIL", [host_missing(removed)])) == []


def test_fail_record_must_state_its_problems(tmp_path):
    exp = build_tree(tmp_path)
    cdir = exp / "campaigns" / RID
    m = json.loads((cdir / "evidence.json").read_text())
    m["status"] = "FAIL"
    files = {p.name: p.read_bytes() for p in cdir.iterdir() if p.name != "evidence.json"}
    write_tree(exp, cdir, files, m)
    probs = lint(exp)
    assert any("FAIL record must state its problems" in p for p in probs)


# ---- campaign manifest citation findings (#641) -------------------------------------------------

def test_the_mismatch_caller_stops_at_a_digest_finding(tmp_path):
    """Mismatch caller: any finding from `check_evidence_dir` ends the record's checks, so a digest
    finding is reported alone -- the usable manifest's status mismatch is not reached."""
    exp = build_tree(tmp_path)
    mp = exp / f"campaigns/{RID}/evidence.json"
    m = json.loads(mp.read_text())
    m["status"] = "FAIL"
    mp.write_text(json.dumps(m, indent=2, sort_keys=True) + "\n")
    assert lint(exp) == [f"{RID}: evidence.json sha256 does not match the one cited in the record's Links"]


def test_missing_citation_precedes_directory_findings(tmp_path):
    exp = build_tree(tmp_path)
    mp = exp / f"campaigns/{RID}/evidence.json"
    rec = exp / f"records/{RID}.md"
    rec.write_text(rec.read_text().replace(f" (evidence.json sha256 `{sha(mp.read_bytes())}`)", ""))
    mp.unlink()
    assert lint(exp) == [
        f"{RID}: Links must cite the evidence.json sha256",
        f"{RID}: {RID}/evidence.json missing",
    ]


# ---- one read per committed campaign deck (#738) ------------------------------------------------

CONTROL_STEM = mm.campaign_stem("r", "tt", "control")


def synthetic_decks(exp):
    return {exp / "campaigns" / RID / f"{mm.campaign_stem('r', 'tt', k)}.spice" for k in ("nominal", "control")}


def test_a_deck_replaced_after_its_first_open_cannot_reach_the_deck_checks(tmp_path, monkeypatch):
    """The report's netlist hash and the skew comparison judge the bytes the file map verified.
    Read again, a control deck swapped after that hash was reported as both a deck the report
    does not pin and not the nominal deck plus the skew; it is not read again, so the verdict
    comes from the one deck the file map verified."""
    exp = build_tree(tmp_path)
    control = exp / "campaigns" / RID / f"{CONTROL_STEM}.spice"
    opened = track_opens(monkeypatch, {control}, b"* swapped\nXR2 a b L=99 mult=1\n")
    assert lint(exp) == []
    assert opened == [control]


def crlf_decks(pin):
    """A tweak rewriting both decks with CRLF line endings; each report's `netlist_sha256` is
    `pin(raw)` of the bytes on disk, and the sample set keeps pinning the rewritten reports."""
    def tw(spec, files, samples, yld):
        for kind, key in (("nominal", "nominal"), ("control", "negative_control")):
            stem = mm.campaign_stem("r", "tt", kind)
            raw = files[f"{stem}.spice"].replace(b"\n", b"\r\n")
            files[f"{stem}.spice"] = raw
            rep = json.loads(files[f"{stem}.report.json"])
            rep["environment"]["netlist_sha256"] = pin(raw)
            rb = json.dumps(rep).encode()
            files[f"{stem}.report.json"] = rb
            samples["derivation"][key]["content_hash"] = f"sha256:{sha(rb)}"
    return tw


def test_a_crlf_deck_is_pinned_as_its_bytes_and_compared_as_read_text_decodes_it(tmp_path, monkeypatch):
    """A deck committed with CRLF line endings: the report's netlist hash is of the raw bytes,
    while the skew comparison sees the text `read_text()` gives, LF only -- both from one open.
    A report pinning that LF text instead is the report-pin finding alone: the file map still
    verifies the CRLF bytes, and the decoded control is still the nominal deck plus the skew."""
    exp = build_tree(tmp_path / "raw", crlf_decks(sha))
    decks = synthetic_decks(exp)
    opened = track_opens(monkeypatch, decks)
    assert lint(exp) == []
    assert Counter(opened) == Counter(decks)
    exp = build_tree(tmp_path / "text", crlf_decks(lambda raw: sha(raw.replace(b"\r\n", b"\n"))))
    assert lint(exp) == [f"{RID}: r-tt-{k}: deck sha256 differs from the netlist hash in the klt report"
                         for k in ("nominal", "control")]


def control_report(files, samples, **change):
    """Rewrite the control deck's report with `change` applied to its environment, the sample set
    still pinning it."""
    rep = json.loads(files[f"{CONTROL_STEM}.report.json"])
    rep["environment"].update(change)
    rb = json.dumps(rep).encode()
    files[f"{CONTROL_STEM}.report.json"] = rb
    samples["derivation"]["negative_control"]["content_hash"] = f"sha256:{sha(rb)}"


def unpinned_report(spec, files, samples, yld):
    control_report(files, samples, netlist_sha256="0" * 64)


def skewed_control_deck(spec, files, samples, yld):
    """A control deck that is not the nominal deck plus the declared skew, pinned consistently."""
    body = b"* deck\nXR2 a b L=99 mult=1\n"
    files[f"{CONTROL_STEM}.spice"] = body
    control_report(files, samples, netlist_sha256=sha(body))


def edit_control_deck_on_disk(exp):
    """The deck on disk is no longer the one evidence.json's file map hashed."""
    deck = exp / "campaigns" / RID / f"{CONTROL_STEM}.spice"
    deck.write_bytes(deck.read_bytes() + b"\n")


# ---- one read per committed campaign report (#753) ------------------------------------------------


def synthetic_reports(exp):
    return {exp / "campaigns" / RID / f"{mm.campaign_stem('r', 'tt', k)}.report.json" for k in ("nominal", "control")}


def test_the_pin_comparisons_reuse_the_file_map_digests(tmp_path, monkeypatch):
    """The deck and report pins are compared with the digests the file map check verified: a
    committed record's re-derivation hashes no member again."""
    def rehash(data):
        raise AssertionError("a verified member was hashed again")
    monkeypatch.setattr(ml, "sha256_bytes", rehash)
    exp = build_tree(tmp_path)
    assert lint(exp) == []


def test_derive_is_handed_the_decks_the_reports_and_the_campaign_json_and_nothing_else(tmp_path, monkeypatch):
    """Retention covers the JSON the re-derivation decodes alongside the decks and the simulator
    reports: the frozen `mc.json`, each request, and each sample set, limits file and yield report
    are handed back as the bytes the file map verified. The batch bookkeeping and the klt
    transcript are hashed for the file map and not handed back."""
    handed, real = {}, ml.derive

    def spy(cdir, rid, m, members):
        handed.update(members)
        return real(cdir, rid, m, members)
    monkeypatch.setattr(ml, "derive", spy)
    exp = build_tree(tmp_path)
    assert lint(exp) == []
    assert set(handed) == {"mc.json", "r-tt.samples.json", "r-tt.limits.json", "r-tt.yield.json"} | {
        f"{mm.campaign_stem('r', 'tt', k)}{suffix}"
        for k in ("nominal", "control") for suffix in (".spice", ".request.json", ".report.json")}


SWAPPED_REPORT = json.dumps({"environment": {"netlist_sha256": "0" * 64, "monte_carlo": {"seed": 8}},
                             "corners": []}).encode()


def test_a_report_replaced_after_its_first_open_cannot_reach_the_report_checks(tmp_path, monkeypatch):
    """The report's run checks and the sample set's derivation pin judge the bytes the file map
    verified. Read again, a control report swapped after that hash was reported as pinning another
    deck, drawn with another seed, with too few samples and not the report the sample set pins; it
    is not read again, so the verdict comes from the one report the file map verified."""
    exp = build_tree(tmp_path)
    control = exp / "campaigns" / RID / f"{CONTROL_STEM}.report.json"
    opened = track_opens(monkeypatch, {control}, SWAPPED_REPORT)
    assert lint(exp) == []
    assert opened == [control]


def edit_control_report_on_disk(exp):
    """The report on disk is no longer the one evidence.json's file map hashed (the sample set
    still pins the original)."""
    report = exp / "campaigns" / RID / f"{CONTROL_STEM}.report.json"
    report.write_bytes(report.read_bytes() + b" ")


def unpinned_samples(spec, files, samples, yld):
    """A sample set whose negative-control pin names a report that is not the committed one."""
    samples["derivation"]["negative_control"]["content_hash"] = "sha256:" + "0" * 64


def reseeded_control_report(spec, files, samples, yld):
    """A control report of another seed; the file map and the sample set pin both cover it."""
    control_report(files, samples, monte_carlo={"seed": 8})


@pytest.mark.parametrize("tweak, after, finding", [
    (None, edit_control_deck_on_disk, f"{RID}: {CONTROL_STEM}.spice sha256 mismatch (evidence was altered)"),
    (unpinned_report, None, f"{RID}: {CONTROL_STEM}: deck sha256 differs from the netlist hash in the klt report"),
    (skewed_control_deck, None, f"{RID}: r-tt: control deck is not the nominal deck plus the declared skew"),
    (None, edit_control_report_on_disk,
     f"{RID}: {CONTROL_STEM}.report.json sha256 mismatch (evidence was altered)"),
    (unpinned_samples, None,
     f"{RID}: r-tt.samples.json: negative_control hash does not pin {CONTROL_STEM}.report.json"),
    (reseeded_control_report, None, f"{RID}: {CONTROL_STEM}: report seed 8 != 7"),
], ids=["deck-file-map", "report-netlist-pin", "control-deck-skew",
        "report-file-map", "sample-report-pin", "report-seed"])
def test_each_deck_or_report_finding_is_reported_alone(tmp_path, tweak, after, finding):
    """Each case reaches its finding with the other checks satisfied. A bad file-map digest
    ends the record's checks before any pin is compared."""
    exp = build_tree(tmp_path, tweak)
    if after:
        after(exp)
    assert lint(exp) == [finding]


def malformed_control_report(spec, files, samples, yld):
    """A control report that is not JSON; the file map and the sample set pin both cover it."""
    files[f"{CONTROL_STEM}.report.json"] = b"{"
    samples["derivation"]["negative_control"]["content_hash"] = "sha256:" + sha(b"{")


def test_a_malformed_report_is_the_unreadable_json_finding_alone(tmp_path, monkeypatch):
    """A report that is not JSON is decoded from the bytes the file map verified: the finding is
    the decode's alone -- the file map verifies those bytes and the sample set pins them -- and
    the report is not opened again for the pin comparison."""
    exp = build_tree(tmp_path, malformed_control_report)
    report = exp / "campaigns" / RID / f"{CONTROL_STEM}.report.json"
    opened = track_opens(monkeypatch, {report})
    probs = lint(exp)
    assert len(probs) == 1 and probs[0].startswith(f"{RID}: unreadable JSON {CONTROL_STEM}.report.json (")
    assert opened == [report]


def incomplete_control(exp, status):
    """What the harness records when the control campaign returns no report: `report: false` and
    no `exec_pdk` in evidence.json, no report on disk, and no sample set or yield report for the
    (receiver, corner). `status` FAIL states the problems the harness states; PASS claims the
    incomplete record."""
    cdir = exp / "campaigns" / RID
    m = json.loads((cdir / "evidence.json").read_text())
    m["status"] = status
    m["problems"] = [] if status == "PASS" else [f"{CONTROL_STEM}: campaign did not complete: null",
                                                 "0 of 1 (receiver, corner) yield reports were produced"]
    m["yields"] = []
    for c in m["campaigns"]:
        if c["kind"] == "control":
            c["report"], c["exec_pdk"] = False, None
    files = {p.name: p.read_bytes() for p in cdir.iterdir() if p.name != "evidence.json"}
    for name in (f"{CONTROL_STEM}.report.json", "r-tt.samples.json", "r-tt.limits.json", "r-tt.yield.json"):
        del files[name]
        (cdir / name).unlink()
    write_tree(exp, cdir, files, m)


@pytest.mark.parametrize("status, findings", [
    ("FAIL", []),
    ("PASS", [f"{RID}: a PASS record has a failing criterion: {CONTROL_STEM}: campaign did not complete (no report)",
              f"{RID}: a PASS record has a failing criterion: yield reports present for [], expected every "
              "(receiver, corner) over the covered corners ['tt']",
              f"{RID}: evidence.json problems disagree with the re-derived list"]),
])
def test_an_incomplete_campaign_without_a_report_takes_the_incomplete_campaign_path(tmp_path, monkeypatch,
                                                                                   status, findings):
    """No report for a campaign that did not complete: the existing findings are its report. The
    absent report is never opened and no pin is compared for it, the nominal report is still read
    once; a FAIL record stating the problem is clean and a PASS record is not."""
    exp = build_tree(tmp_path)
    incomplete_control(exp, status)
    nominal = exp / "campaigns" / RID / f"{mm.campaign_stem('r', 'tt', 'nominal')}.report.json"
    opened = track_opens(monkeypatch, synthetic_reports(exp))
    assert lint(exp) == findings
    assert opened == [nominal]


def test_a_declared_report_without_verified_bytes_is_a_finding(tmp_path, monkeypatch):
    """A campaign that declares a report the file map does not list and that is not on disk: the
    member checks report nothing for it, so `derive` reports the unreadable-JSON finding it
    raised when it opened the absent file, and nothing further is checked for it."""
    exp = build_tree(tmp_path)
    cdir = exp / "campaigns" / RID
    m = json.loads((cdir / "evidence.json").read_text())
    files = {p.name: p.read_bytes() for p in cdir.iterdir() if p.name != "evidence.json"}
    report = cdir / f"{CONTROL_STEM}.report.json"
    del files[report.name]
    report.unlink()
    write_tree(exp, cdir, files, m)
    nominal = cdir / f"{mm.campaign_stem('r', 'tt', 'nominal')}.report.json"
    opened = track_opens(monkeypatch, synthetic_reports(exp))
    assert lint(exp) == [f"{RID}: unreadable JSON {report.name} ({el.missing_file(report)})"]
    assert opened == [nominal]


# ---- one read per committed campaign JSON document (#757) ----------------------------------------

DOCUMENTS = ("mc.json", f"{CONTROL_STEM}.request.json", "r-tt.yield.json", "r-tt.samples.json", "r-tt.limits.json")
SPEC_FINDING = f"{RID}: frozen mc.json is missing or not a {mm.SCHEMA} document"
BESIDE_UNREADABLE = [(n, [SPEC_FINDING] if n == "mc.json" else []) for n in DOCUMENTS]


def swapped_json(name: str) -> bytes:
    """Bytes that, served in place of the committed `name` on a later read, fail its checks:
    another seed in the frozen spec, another backend in a request, a failing yield report, a
    sample set pinning another report and other limits."""
    spec = synth_spec()
    request = mm.build_request(spec, spec["receivers"][0], spec["corners"][0], True, f"{CONTROL_STEM}.spice")
    return {
        "mc.json": json.dumps(dict(spec, monte_carlo={"n": 400, "n_control": 50, "seed": 8, "vary": "mismatch"})),
        f"{CONTROL_STEM}.request.json": json.dumps(dict(request, backend="local")),
        "r-tt.yield.json": json.dumps({"status": "fail", "measurements": []}),
        "r-tt.samples.json": json.dumps({"derivation": {k: {"content_hash": "sha256:" + "0" * 64}
                                                        for k in ("nominal", "negative_control")}}),
        "r-tt.limits.json": "{}",
    }[name].encode()


@pytest.mark.parametrize("name", DOCUMENTS)
def test_a_json_document_replaced_after_its_first_open_cannot_reach_its_checks(tmp_path, monkeypatch, name):
    """Each JSON document the verdict is derived from is decoded from the bytes the file map
    verified. Read again, a document swapped after that hash fails its own checks; it is not read
    again, so the verdict comes from the one document the file map verified. The swapped document
    is not a benign one: handed to `derive` in place of the verified bytes -- what a second read
    would have served -- it fails the checks it was denied."""
    exp = build_tree(tmp_path)
    doc = exp / "campaigns" / RID / name
    opened = track_opens(monkeypatch, {doc}, swapped_json(name))
    assert lint(exp) == []
    assert opened == [doc]
    cdir = exp / "campaigns" / RID
    m = json.loads((cdir / "evidence.json").read_text())
    members = {p.name: p.read_bytes() for p in cdir.iterdir() if p.name != "evidence.json"}
    members[name] = swapped_json(name)
    failing, bad = ml.derive(cdir, RID, m, members)
    assert failing or bad


def edit_on_disk(exp, name):
    """The member on disk is no longer the one evidence.json's file map hashed."""
    p = exp / "campaigns" / RID / name
    p.write_bytes(p.read_bytes() + b" ")


@pytest.mark.parametrize("name", DOCUMENTS)
def test_a_json_document_changed_before_its_first_read_is_the_digest_finding_alone(tmp_path, monkeypatch, name):
    """A required JSON member changed before the lint's first read of it: the file map's digest
    is taken over the changed bytes, so the finding is the digest mismatch alone, and the document
    is not opened again for the checks the digest finding ended."""
    exp = build_tree(tmp_path)
    edit_on_disk(exp, name)
    doc = exp / "campaigns" / RID / name
    opened = track_opens(monkeypatch, {doc})
    assert lint(exp) == [f"{RID}: {name} sha256 mismatch (evidence was altered)"]
    assert opened == [doc]


def remove_member(exp, name):
    """Take `name` out of the record entirely -- neither listed in the file map nor on disk --
    so the member checks say nothing about it."""
    cdir = exp / "campaigns" / RID
    m = json.loads((cdir / "evidence.json").read_text())
    files = {p.name: p.read_bytes() for p in cdir.iterdir() if p.name != "evidence.json"}
    del files[name]
    (cdir / name).unlink()
    write_tree(exp, cdir, files, m)


@pytest.mark.parametrize("name, beside", BESIDE_UNREADABLE)
def test_a_required_json_member_absent_from_the_verified_file_map_is_the_unreadable_json_finding(
        tmp_path, name, beside):
    """A document the verdict needs that the file map does not list and that is not on disk: the
    member checks report nothing for it, so `derive` reports the unreadable-JSON finding for it
    (the one opening the absent file raised), with the frozen spec's own finding beside it for
    `mc.json`, and nothing further is checked for it."""
    exp = build_tree(tmp_path)
    remove_member(exp, name)
    missing = el.missing_file(exp / "campaigns" / RID / name)
    assert lint(exp) == [f"{RID}: unreadable JSON {name} ({missing})"] + beside


def rewrite_member(exp, name, data):
    """Replace member `name`'s bytes and hash them into the file map: the file map now verifies
    `data`."""
    cdir = exp / "campaigns" / RID
    m = json.loads((cdir / "evidence.json").read_text())
    files = {p.name: p.read_bytes() for p in cdir.iterdir() if p.name != "evidence.json"}
    files[name] = data
    write_tree(exp, cdir, files, m)


@pytest.mark.parametrize("name, beside", BESIDE_UNREADABLE)
def test_a_malformed_required_json_member_is_the_unreadable_json_finding_alone(tmp_path, monkeypatch, name, beside):
    """A required JSON member that is not JSON is decoded from the bytes the file map verified:
    the finding is the decode's alone (the frozen spec's own finding beside it for `mc.json`), and
    the member is not opened again."""
    exp = build_tree(tmp_path)
    rewrite_member(exp, name, b"{")
    doc = exp / "campaigns" / RID / name
    opened = track_opens(monkeypatch, {doc})
    probs = lint(exp)
    assert len(probs) == 1 + len(beside) and probs[0].startswith(f"{RID}: unreadable JSON {name} (")
    assert probs[1:] == beside
    assert opened == [doc]


@pytest.mark.parametrize("name", ["klt-batch-set.json", "klt-stderr.txt"])
def test_batch_bookkeeping_and_the_transcript_stay_hash_only(tmp_path, name):
    """The batch bookkeeping and the klt transcript stay on the hash-only path: each is still
    verified against the file map, so one changed on disk is the digest finding alone, and the
    retention test above shows neither is handed to `derive`."""
    exp = build_tree(tmp_path)
    edit_on_disk(exp, name)
    assert lint(exp) == [f"{RID}: {name} sha256 mismatch (evidence was altered)"]


# ------------------------------------------------- corner-scoped runs and records (--corner, #268)

SECOND = {"id": "binding", "process": "ff_mm", "temperature_c": 100.0, "supply_v": 3.0, "basis": "b2"}


def declare_two_corners(spec, files, samples, yld):
    """Frozen mc.json declares tt + binding; the record (built for tt only) covers tt alone."""
    frozen = json.loads(files["mc.json"])
    frozen["corners"].append(copy.deepcopy(SECOND))
    files["mc.json"] = json.dumps(frozen).encode()


def test_select_corners_scopes_by_id_preserving_spec_order():
    spec = mm.load_spec(SIM / "driver-matching-mismatch")
    assert [c["id"] for c in mm.select_corners(spec, None)] == [c["id"] for c in spec["corners"]]
    assert [c["id"] for c in mm.select_corners(spec, ["tt"])] == ["tt"]
    # a repeated id selects once, and the result follows mc.json order, not the flag order
    assert [c["id"] for c in mm.select_corners(spec, ["tt", "tt"])] == ["tt"]
    assert [c["id"] for c in mm.select_corners(spec, ["fs100v30", "tt"])] == ["tt", "fs100v30"]
    # --corner tt is 2 receivers x 1 corner x (nominal, control) = 4 requests, not 16
    assert len(spec["receivers"]) * len(mm.select_corners(spec, ["tt"])) * 2 == 4
    assert len(spec["receivers"]) * len(mm.select_corners(spec, None)) * 2 == 16


def test_bogus_corner_id_errors_naming_the_declared_ids():
    spec = mm.load_spec(SIM / "driver-matching-mismatch")
    with pytest.raises(mm.MismatchError) as exc:
        mm.select_corners(spec, ["tt", "nope"])
    assert "nope" in str(exc.value) and "fs100v36" in str(exc.value)
    # and through the CLI, without needing klt, the PDK or the artifact store
    import run_mismatch
    assert run_mismatch.main(["driver-matching-mismatch", "--corner", "nope", "--no-write"]) == 3


def test_a_corner_scoped_record_passes_the_lint(tmp_path):
    assert lint(build_tree(tmp_path, declare_two_corners)) == []


def test_a_corner_scoped_record_names_the_corners_it_covers():
    spec = synth_spec()
    spec["corners"].append(copy.deepcopy(SECOND))
    m = {"experiment": "x", "status": "PASS", "problems": [], "corners": [spec["corners"][0]],
         "monte_carlo": spec["monte_carlo"], "yield": spec["yield"], "campaigns": [], "yields": [],
         "klt_version": "k", "started_utc": "t", "author": "a", "git": {"head": "h", "dirty": False},
         "pdk": {"name": "sky130A", "open_pdks_commit": "c", "lib_sha256": "s"}}
    partial = mm.render_record(spec, RID, m, ("0" * 64, []))
    assert "covers 1 of the 2 corner(s) mc.json declares" in partial
    assert "makes no claim about `binding`" in partial
    # a full-coverage record says so instead, and never claims a corner it did not run
    m["corners"] = spec["corners"]
    full = mm.render_record(spec, RID, m, ("0" * 64, []))
    assert "covers all 2 corner(s) mc.json declares" in full and "makes no claim" not in full


def test_a_record_covering_an_undeclared_corner_is_rejected(tmp_path):
    def tw(spec, files, samples, yld):
        spec["corners"].append(copy.deepcopy(SECOND))  # into the manifest only; mc.json is frozen above
    probs = lint(build_tree(tmp_path, tw))
    assert any("covers corner 'binding', which the frozen mc.json does not declare" in p for p in probs)


def test_a_covered_corner_whose_definition_differs_is_rejected(tmp_path):
    def tw(spec, files, samples, yld):
        spec["corners"][0]["temperature_c"] = 85.0  # same id, altered corner, after mc.json was frozen
    probs = lint(build_tree(tmp_path, tw))
    assert any("covered corner 'tt' differs from the corner the frozen mc.json declares" in p for p in probs)


@pytest.mark.parametrize("value", [None, [], "tt", [{"process": "tt_mm"}]])
def test_a_missing_or_empty_coverage_declaration_is_rejected(tmp_path, value):
    """Fail closed: no coverage declaration must never read as 'no campaigns expected'."""
    exp = build_tree(tmp_path)
    cdir = exp / "campaigns" / RID
    m = json.loads((cdir / "evidence.json").read_text())
    if value is None:
        del m["corners"]
    else:
        m["corners"] = value
    files = {p.name: p.read_bytes() for p in cdir.iterdir() if p.name != "evidence.json"}
    write_tree(exp, cdir, files, m)
    probs = lint(exp)
    assert probs and any("corners" in p for p in probs), probs
    # the record must not lint clean, and must not be read as a complete zero-corner claim
    assert not any("expected every (receiver, corner)" in p for p in probs)


def test_a_corner_scoped_record_still_demands_every_covered_campaign(tmp_path):
    """Scoping coverage must not let a record drop a campaign inside the corners it does claim."""
    def tw(spec, files, samples, yld):
        declare_two_corners(spec, files, samples, yld)
    exp = build_tree(tmp_path, tw)
    cdir = exp / "campaigns" / RID
    m = json.loads((cdir / "evidence.json").read_text())
    m["campaigns"] = [c for c in m["campaigns"] if c["kind"] != "control"]
    files = {p.name: p.read_bytes() for p in cdir.iterdir() if p.name != "evidence.json"}
    write_tree(exp, cdir, files, m)
    assert any("x (nominal, control)" in p for p in lint(exp))


def test_only_still_cannot_be_recorded_and_does_not_widen_the_corner_scope(monkeypatch):
    """--only stays a no-write debugging subset; --corner is the recordable one."""
    checks = []
    monkeypatch.setattr(mm.es, "preflight", lambda: None)
    monkeypatch.setattr(mm.runner, "check_env_with_sections",
                        lambda m: checks.append(m) or ({"lib": "x"}, ["tt_mm", "fs_mm", "sf_mm", "ff_mm"]))
    monkeypatch.setattr(mm.runner, "lib_section_includes_bytes",
                        lambda lib_bytes: pytest.fail("the library was parsed again after the PDK check"))
    monkeypatch.setattr(mm, "_run", lambda *a, **k: pytest.fail("submitted a request"))
    for corners in (None, ["tt"]):  # the refusal is unchanged, with or without a corner scope
        with pytest.raises(mm.MismatchError, match="a subset run cannot be recorded"):
            mm.run("driver-matching-mismatch", "klt", None, 4, True, ["match"], corner_ids=corners)
    # the library is checked once per run, not once per selected corner, and never parsed again (#413, #796)
    assert len(checks) == 2
    # --only narrows campaign stems within the selected corners; it names no corner of its own
    spec = mm.load_spec(SIM / "driver-matching-mismatch")
    stems = [mm.campaign_stem(r["id"], c["id"], k) for r in spec["receivers"]
             for c in mm.select_corners(spec, ["tt"]) for k in ("nominal", "control")]
    assert stems == ["match-tt-nominal", "match-tt-control", "xover-tt-nominal", "xover-tt-control"]


# ---- the model library is read once per run (#796) ---------------------------------------------

TT_MM = b".lib tt_mm\n.include corners/tt.spice\n.endl\n"
#: The synthetic library a fixture matrix pins (`install_pinned_pdk`): the approved base sections and `tt_mm`.
PINNED_LIBRARY = approved_library() + TT_MM


def install_pinned_pdk(home: Path, sim: Path, monkeypatch) -> Path:
    """Install `PINNED_LIBRARY` as the fake `home`'s `~/.ciel/sky130A` at the pinned revision, and
    write `sim/corners.json` as the committed matrix with `lib_sha256` pinning that library, so a
    run under `sim` preflights the real `check_env` and meets the pin as a host with the pinned PDK
    does. Returns the installed model library's path."""
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("PDK_ROOT", raising=False)
    corners = json.loads((SIM / "corners.json").read_text())
    corners["pdk"]["lib_sha256"] = sha(PINNED_LIBRARY)
    (sim / "corners.json").write_text(json.dumps(corners, indent=2) + "\n")
    lib = fake_tree(home / ".ciel", NEW) / "libs.tech" / "ngspice" / "sky130.lib.spice"
    lib.write_bytes(PINNED_LIBRARY)
    return lib


@pytest.fixture
def installed_pdk(tmp_path, monkeypatch):
    """The synthetic experiment under a fake HOME whose `~/.ciel/sky130A` is at the pinned revision
    and holds the library the experiment's matrix pins (`install_pinned_pdk`), so a run preflights
    the real `check_env`. Returns the installed model library's path."""
    sim = tmp_path / "sim"
    exp = sim / "x-mismatch"
    (exp / "testbench").mkdir(parents=True)
    (exp / "testbench/mc.json").write_text(json.dumps(synth_spec()))
    (exp / "testbench/t.spice").write_text("* deck\nXR2 a b L=14 mult=1\n")
    monkeypatch.setattr(mx, "SIM_DIR", sim)
    monkeypatch.setattr(mm.runner, "WORK_DIR", sim / ".work")
    monkeypatch.setattr(mm, "_run", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("submitted")))
    return install_pinned_pdk(tmp_path / "home", sim, monkeypatch)


def test_mismatch_preflight_opens_the_library_once(installed_pdk, monkeypatch):
    """One open of the model library per Monte Carlo run: the base-matrix check and the digest read
    it, and the availability of the mismatch sections (here `tt_mm`, which no base matrix names)
    comes from that same read. This was two opens for the PDK check plus a third for the parse."""
    opened = track_opens(monkeypatch, {installed_pdk})
    with pytest.raises(RuntimeError, match="submitted"):  # the preflight passed; the stub stops the run
        mm.run("x-mismatch", "klt", None, 4, False)
    assert opened == [installed_pdk]


def test_a_mismatch_section_only_the_replacement_library_declares_is_refused(installed_pdk, monkeypatch):
    """The library on disk lacks `tt_mm`; from its second open on, every read is served a
    replacement that declares it (the pinned library itself). The run still refuses the missing
    section -- availability is judged by the one read the PDK check made -- so no request is built."""
    installed_pdk.write_bytes(approved_library())
    opened = track_opens(monkeypatch, {installed_pdk}, PINNED_LIBRARY)
    with pytest.raises(mm.MismatchError, match=r"has no \.lib section\(s\) \['tt_mm'\]"):
        mm.run("x-mismatch", "klt", None, 4, False)
    assert opened == [installed_pdk]


def test_execution_host_check_judges_the_digest_of_the_library_the_preflight_read(installed_pdk, monkeypatch,
                                                                                 capsys):
    """The `lib_sha256` the execution-host check holds is the preflight read's: a batch report whose
    `models_lib_sha256` is not the digest of the installed library is a BATCH ERROR naming both."""
    digest = hashlib.sha256(installed_pdk.read_bytes()).hexdigest()

    def batch(cmd, cwd, env=None):
        envelope = {"requests": []}
        for arg in cmd:
            if arg.endswith(".request.json"):
                stem = arg.removesuffix(".request.json")
                out = cwd / "out" / f"{stem}.request"
                out.mkdir(parents=True)
                (out / "report.json").write_text(json.dumps({
                    "environment": {"models_lib_sha256": "0" * 64,
                                    "remote": {"job_id": "klt-sim-test",
                                               "worker_environment": {"pdk": {"models_staged": True}}}},
                    "provenance": {"pdk": {"version": f"open_pdks {NEW}"}},
                    "corners": [{"status": "pass", "monte_carlo": {"sample_index": i}} for i in range(4)]}))
                envelope["requests"].append({"request": arg, "report": f"out/{stem}.request/report.json",
                                              "job_ids": ["klt-sim-test"]})
        return type("P", (), {"returncode": 0, "stdout": json.dumps(envelope), "stderr": ""})()

    monkeypatch.setattr(mm, "_run", batch)
    assert mm.run("x-mismatch", "klt", None, 4, False) == 2
    assert f"models library sha256 {'0' * 64} != pinned {digest}" in capsys.readouterr().out


def to_stored(tmp_path):
    """Turn the synthetic committed record into a stored one: manifest + table, no campaigns/ dir."""
    import shutil
    from harness import evidence_store as es
    exp = build_tree(tmp_path)
    cdir = exp / "campaigns" / RID
    rows = [{"name": p.name, "size": p.stat().st_size, "sha256": sha(p.read_bytes())} for p in sorted(cdir.iterdir())]
    shutil.rmtree(cdir)
    mpath = tmp_path / es.manifest_rel("x-mismatch", RID)
    mpath.parent.mkdir(parents=True)
    mpath.write_text(json.dumps({"schema_version": 1, "entries": [
        {"sha256": r["sha256"], "size": r["size"], "kind": "evidence", "name": f"x-mismatch/{RID}/{r['name']}",
         "producer": {"tool": "klt", "version": "t", "loom.repo": "o/r", "commit": None},
         "uri": f"artifact:evidence/o__r/{r['sha256']}"} for r in rows if r["size"]]}, indent=2) + "\n")
    rec = exp / "records" / f"{RID}.md"
    lines = rec.read_text().splitlines()
    lines = [f"- **Links**: sim/x-mismatch/testbench/, {es.manifest_rel('x-mismatch', RID)} (manifest sha256 `{sha(mpath.read_bytes())}`)"
             if l.startswith("- **Links**") else l for l in lines]
    rec.write_text("\n".join(lines + [""] + es.stored_table(
        [dict(r, name=f"x-mismatch/{RID}/{r['name']}") for r in rows]) + [""]))
    return exp, mpath


def test_stored_record_passes_the_lint(tmp_path):
    exp, _ = to_stored(tmp_path)
    assert lint(exp) == []


def test_stored_record_with_tampered_manifest_fails(tmp_path):
    exp, mpath = to_stored(tmp_path)
    mpath.write_text(mpath.read_text() + " ")
    assert any("manifest sha256 does not match" in p for p in lint(exp))


def test_stored_record_with_missing_manifest_fails(tmp_path):
    exp, mpath = to_stored(tmp_path)
    mpath.unlink()
    assert any("is missing" in p for p in lint(exp))


def test_stored_record_must_not_also_commit_campaigns(tmp_path):
    exp, _ = to_stored(tmp_path)
    (exp / "campaigns" / RID).mkdir(parents=True)
    assert any("is committed but the record cites stored evidence" in p for p in lint(exp))


# ---- a stored campaign summary is the shared check's, once (#806) ---------------------------------

def test_a_campaign_summary_is_reported_once_and_the_legacy_orphan_check_stays(tmp_path):
    """Beside a committed record, a stored summary and an uncited legacy `campaigns/<id>/`
    directory: the combined lint reports each once, the summary by its path. `mismatch_lint`
    leaves the summaries to the shared check of `evidence_lint.lint_all` -- read by both, the
    damaged one would be reported twice -- and keeps reporting the uncited directory."""
    exp = build_tree(tmp_path)
    shutil.copy(SIM / "corners.json", exp.parent / "corners.json")
    summary = exp / "campaigns" / f"{RID}-probe.md"
    summary.write_text(f"- **Manifest**: manifests/artifacts/x-mismatch-probe.manifest.json "
                       f"(manifest sha256 `{sha(b'')}`)\n")
    uncited = exp / "campaigns" / f"{RID[:-1]}1"
    uncited.mkdir()
    missing = "cited manifest manifests/artifacts/x-mismatch-probe.manifest.json is missing"
    assert el.lint_all(exp.parent) == [f"x-mismatch: campaigns/{summary.name}: {missing}",
                                       f"x-mismatch: campaigns/{uncited.name}: no summary record cites it"]
    assert ml.lint_experiment(exp) == [f"campaigns/{uncited.name}: no summary record cites it"]
    summary.unlink()
    uncited.rmdir()
    assert el.lint_all(exp.parent) == []


def test_recorded_run_fails_closed_before_submitting(monkeypatch):
    from harness import evidence_store as es

    def fail_store_preflight():
        raise es.StoreUnavailable("no broker")

    monkeypatch.setattr(es, "preflight", fail_store_preflight)
    monkeypatch.setattr(mm.runner, "check_env_with_sections",
                        lambda matrix: pytest.fail("PDK check reached without a successful store preflight"))
    monkeypatch.setattr(mm, "_run",
                        lambda *a, **k: pytest.fail("submission reached without a successful store preflight"))
    with pytest.raises(es.StoreUnavailable):
        mm.run("diff-receiver-mismatch", "klt", None, 4, True)
    import run_mismatch
    assert run_mismatch.main(["diff-receiver-mismatch"]) == 4


def test_a_yield_name_with_an_embedded_nul_is_an_unreadable_json_finding(tmp_path):
    """A manifest-supplied name no file can have is a finding, not a crash of the lint."""
    exp = build_tree(tmp_path)
    cdir = exp / "campaigns" / RID
    m = json.loads((cdir / "evidence.json").read_text())
    name = "yield\0.json"
    m["yields"][0]["yield"] = name
    write_tree(exp, cdir, {n: (cdir / n).read_bytes() for n in m["files"]}, m)
    findings = lint(exp)
    assert len(findings) == 1 and findings[0].startswith(f"{RID}: unreadable JSON {name} (")
