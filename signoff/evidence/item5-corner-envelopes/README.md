# Item 5 citations: store-pinned `klt sim` corner reports

Seven `*.report.json` files are here: the six **cited** limit-carrying 45-point
`klt sim` corner reports of the analog testbenches, and one superseded copy.
The first five citations are #401 Part A's records, committed so the signoff
grader can read their verdicts offline (#458, #401 Part B); the pull-up
citation is that bench's 2026-12-21 re-run (#864), whose claim states the
enable and disable states that row `6-16` is cited for. Its 2026-11-23
predecessor, which #458 cited for `6-14` alone, stays beside them uncited
(recorded results are append-only; it is listed under "Superseded" below).
They are the stored bytes, unchanged: each was fetched from the fleet
artifact store through its committed `manifests/artifacts/*.manifest.json`
and hashes to that manifest's recorded sha256 for the entry (`check.py`
re-hashes every cited one on each run; a hand-edited report fails the gate
and is not re-pinnable). **No report was re-derived, and no simulation was
run for the five unchanged citations; the pull-up record is a new batch
run** (job `klt-sim-7a6b3ad1c146`, after one attempt the fleet refused for
capacity, record `20261221-190447-de63462`).

- **Why this exists**: issue #458. Part A gave every section 6 row the
  manifest covers a limit-carrying stored envelope, but the `5.analog`
  citations still pointed at the zero-limit 2026-10-20 reports, which grade
  `no_limits_checked`. A citation whose bytes stay only in the store is not
  gradeable offline (`invalid_evidence`), and a `file` that is an
  `artifact:` URI needs a broker the `signoff` CI job does not have. The
  operator ruling on klayout-tools#5963 (option a) settled the shape: the
  verdict-bearing envelope stays **file-backed and committed** and is read
  from git; only a companion object may be store-pinned. The grade is a pure
  function of the git tree: no broker is contacted and no bytes are fetched
  at grade time.
- **Why here, and not under `sim/<bench>/corners/<record>/`** where the
  earlier citations lived: post-[#194](https://github.com/2AMLogic/sky130-usb2-phy/issues/194)
  runs commit only their store manifests, and the artifact-manifest lint
  refuses a stored object that is also committed under its own run directory.
  Staging `report.json` at that path fails `scripts/check_artifact_manifests.py`
  with, verbatim, `stored object <bench>/<record>/report.json is also
  committed at sim/<bench>/corners/<record>/report.json` (measured
  2026-12-07, exit 1). The committed copy therefore lives under
  `signoff/evidence/`, the location item 6's store-pinned reports took in
  #331, and this README is the record of that.
- **What the pin is**: `content_hash` is the report's own recorded
  `provenance.input.content_hash` -- the sha256 of the netlist the run
  simulated -- because that is the field klt 0.10.0 compares against the
  manifest's pin. It is **not** the report file's sha256: the first grade of
  a file-hash pin rendered `stale_evidence` with `pin_is_envelope_file_hash:
  true` and the hint to pin `provenance.input.content_hash` instead. The old
  file-hash pins were never the grader's contract; they passed only because a
  zero-limit report is refused as `no_limits_checked` before any pin is
  compared, and the first limit-carrying citation is the first to exercise
  the comparison. Byte identity with the store is enforced separately, by
  `check.py`, against the store manifest's recorded sha256 for the entry.
- **Fetched**: 2026-12-07 with `klt artifact get MANIFEST#NAME -o FILE`,
  which writes a file only when its recomputed sha256 matches the manifest
  and the key; each committed copy was then re-hashed independently against
  the store manifest (6/6 identical). The pull-up re-run's envelope was
  fetched and re-hashed the same way on 2026-12-21 (1/1 identical). The
  store manifests' producer versions differ per record (klt `0.9.3.dev…` for
  the five, `0.10.10.dev…` for the pull-up re-run, whose fleet runner was
  klt `0.10.0` and whose report is schema 4 where the five are schema 3);
  producer and grader are pinned separately, exactly as for the item 6
  reports.

## Provenance

| Committed report | Rows | Record (batch job) | Store entry `NAME` | Report sha256 (store manifest = committed bytes) | `provenance.input.content_hash` (the manifest's `content_hash` pin) |
|---|---|---|---|---|---|
| `driver-static-20261120-231636-18ee366.report.json` | `6-04`, `6-05`, `6-08` | `20261120-231636-18ee366` ([record](../../../sim/driver-static/records/20261120-231636-18ee366.md), `klt-sim-eaeda7477b78`) | `driver-static/20261120-231636-18ee366/report.json` | `a95526dc2be174b65af2c602ebc090db14eb51be50b67159ed6256488a6a8079` | `sha256:2f870ee38ae59b917053efc6dd28a1e12babed8d66ff991638535bcfe5743845` |
| `driver-signal-quality-20261122-153200-e260498.report.json` | `6-06`, `6-07` | `20261122-153200-e260498` ([record](../../../sim/driver-signal-quality/records/20261122-153200-e260498.md), `klt-sim-f70d86ecaf42`) | `driver-signal-quality/20261122-153200-e260498/report.json` | `e04219cc9a1b2095bd3f7b04832b030f53a431bb3c4a5daf2a07db1bc2a4a400` | `sha256:eec09714b6021b042a0c9f8c97e14346403580f529045be43f89bcb88d18aa35` |
| `diff-receiver-sensitivity-20261123-010210-c05f5e3.report.json` | `6-09`, `6-10` | `20261123-010210-c05f5e3` ([record](../../../sim/diff-receiver-sensitivity/records/20261123-010210-c05f5e3.md), `klt-sim-3f4e30bcb82e`) | `diff-receiver-sensitivity/20261123-010210-c05f5e3/report.json` | `3b62f816a436e892b53929f4a3e955b42c5ccf1f7c72542cdd13774cc91214be` | `sha256:ce5d574d8c198942f294dfa3758acce029edc3c315a89c28a8ac26c77ac20199` |
| `se-receiver-dp-thresholds-20261123-021027-1a917d6.report.json` | `6-11` | `20261123-021027-1a917d6` ([record](../../../sim/se-receiver-dp-thresholds/records/20261123-021027-1a917d6.md), `klt-sim-1bee6dd7a9db`) | `se-receiver-dp-thresholds/20261123-021027-1a917d6/report.json` | `3b6c15c05cb33bf893d8cdcdfb649987f4848e8dba5627c4048832813946a8d2` | `sha256:3ecab9c696ba521515c5d1a957602a6fd028d45f0934cf43609b373935d25e91` |
| `se-receiver-dm-thresholds-20261123-021301-1a917d6.report.json` | `6-11` | `20261123-021301-1a917d6` ([record](../../../sim/se-receiver-dm-thresholds/records/20261123-021301-1a917d6.md), `klt-sim-75ddf3c7d56c`) | `se-receiver-dm-thresholds/20261123-021301-1a917d6/report.json` | `25cffd79a5a4e45d97b3810a82d0bb08ea6c93a8dd142e27ee4e77aa0127b5aa` | `sha256:08098f1c4b605f57fd9edc2bb9c6d8dddc5395645255202bc4a6033e50a77943` |
| `dplus-pullup-tolerance-20261221-192209-55ced69.report.json` | `6-14`, `6-16` | `20261221-192209-55ced69` ([record](../../../sim/dplus-pullup-tolerance/records/20261221-192209-55ced69.md), `klt-sim-7a6b3ad1c146`) | `dplus-pullup-tolerance/20261221-192209-55ced69/report.json` | `3c4c83e243a9aacbce584c32189c5b90dbb2cf012710c780c7dca93d7727d56b` | `sha256:37910a13760838517c95975d3b02dbc032c1e2b1efb05baf97ca7e500a9266c2` |

The row each citation declares is the row the testbench measures, unchanged
from the 2026-10-20 citations these replace, except that the pull-up citation
declares `6-16` as well since #864: the analog side of the pull-up
control-interface row, which is the same report's enabled ladder (the `6-14`
measurement) and disabled state (`voff_d1_v` / `voff_d0_v` at or below 0.8 V).
Every record is a PASS over the full 45-point matrix (5 process x 3
temperature x 3 supply), schematic level, deterministic, with the per-corner
envelope limits generated from the ratified row table by
`sim/harness/spec_limits.py`. The pull-up re-run simulates the same netlist
(the pin above is its predecessor's) from a byte-identical request and
reproduces all 65 measurement ranges and the 45 per-corner selections exactly.

### Superseded

| Committed report | Rows it was cited for | Record (batch job) | Store entry `NAME` | Report sha256 (store manifest = committed bytes) | `provenance.input.content_hash` |
|---|---|---|---|---|---|
| `dplus-pullup-tolerance-20261123-021530-1a917d6.report.json` | `6-14` (by #458, until #864) | `20261123-021530-1a917d6` ([record](../../../sim/dplus-pullup-tolerance/records/20261123-021530-1a917d6.md), `klt-sim-7cccd29d10bb`) | `dplus-pullup-tolerance/20261123-021530-1a917d6/report.json` | `edd1f12084cf59a53925eb583405b3d4c61411687c9e65a2d8451c18760cdfb6` | `sha256:37910a13760838517c95975d3b02dbc032c1e2b1efb05baf97ca7e500a9266c2` |

It is not cited: its own claim calls the disabled state engineering data,
and a citation must not assert more than its record does. It stays in the
tree as the stored verdict of a PASS record, and its store manifest stays
committed.

## What is committed, and what is not

Only the verdict envelopes are committed, as signoff evidence: the six
cited ones (177 kB - 1 MB each, 3 178 300 bytes in all) and the superseded
pull-up envelope (511 463 bytes). Each run's `evidence.json`, per-corner
ngspice logs, `tb.json`, `request.json`, `corners.json` and `klt-stderr.txt`
stay in the artifact store under their manifests
([`manifests/artifacts/README.md`](../../../manifests/artifacts/README.md));
nothing about the store layout changed. This directory is the one place the
store convention's "git keeps only the manifests" sentence does not hold for
these runs -- the narrow exception #331 first ratified for signoff, recorded
here and in [`signoff/README.md`](../../README.md)'s item 5 row because
[`manifests/artifacts/README.md`](../../../manifests/artifacts/README.md) is
append-only evidence and is not edited; a run record still commits no bytes.

## Re-verify against the store

Needs `$KLT_ARTIFACT_BROKER` and the pinned wheel; the gate itself never
does. From the repository root:

```bash
VER=$(python3 -c 'import json;print(json.load(open("signoff/toolchain.json"))["klt"]["package_version"])')
python3 - "$VER" <<'EOF'
import json, subprocess, sys
from pathlib import Path
ver = sys.argv[1]
for cite in json.load(open("signoff/block-manifest.json"))["evidence"]["5.analog"]:
    ref = f"{cite['artifact_manifest']}#{cite['artifact_member']}"
    got = subprocess.run(["uvx", "--from", f"klayout-tools=={ver}", "klt", "artifact", "get", ref, "-o", "-", "--force"],
                         capture_output=True, check=True).stdout
    committed = Path(cite["file"]).read_bytes()
    print(("ok  " if got == committed else "DIFF"), cite["file"], "<-", ref)
EOF
```

Offline, `python3 signoff/check.py --pins-only` is the same check reduced to
its structural form: it re-hashes each cited report against its store
manifest's recorded sha256, and each citation's `content_hash` against the
`provenance.input.content_hash` the committed report records (the superseded
pull-up envelope is not cited, so only its own store manifest speaks for it).

## Citation

`signoff/block-manifest.json` `evidence."5.analog"` cites each report as

```json
{
  "file": "signoff/evidence/item5-corner-envelopes/se-receiver-dp-thresholds-20261123-021027-1a917d6.report.json",
  "content_hash": "sha256:3ecab9c696ba521515c5d1a957602a6fd028d45f0934cf43609b373935d25e91",
  "rows": ["6-11"],
  "artifact_manifest": "manifests/artifacts/se-receiver-dp-thresholds-20261123-021027-1a917d6.manifest.json",
  "artifact_member": "se-receiver-dp-thresholds/20261123-021027-1a917d6/report.json"
}
```

`file` is the envelope the grader reads and `content_hash` is the input hash
it records (the grader echoes it with `input_verified: null`; it re-hashes
neither the netlist nor the report). `artifact_manifest` + `artifact_member`
name the store entry the committed bytes must equal; the grader ignores the
two keys for this item (verified: a citation with and without them grades
identically), and `check.py` is what enforces them.

## Observed (per report, as graded by klt 0.10.0)

Every limit is the ratified one; nothing was relaxed. "Limits" counts the
measurements that carry a bound; every one passed at all 45 corners.

| Report | Rows | Limits | Limit-bearing measurements | Graded |
|---|---|---|---|---|
| `driver-static` | `6-04`, `6-05`, `6-08` | 10 of 57 | `voh_*_v`, `voh15_*_v` 2.8-3.6 V; `vol_*_v` 0.0-0.3 V (`6-04`); `rout_high_*_ohm`, `rout_low_*_ohm` 28-44 ohm (`6-05`) | met |
| `driver-signal-quality` | `6-06`, `6-07` | 10 of 51 | `trise_*_ns`, `tfall_*_ns` 4-20 ns and `trf_*_ratio` 0.9-1.1 (`6-06`); `vcross_rise_v`, `vcross_fall_v` 1.3-2.0 V (`6-07`) | met |
| `diff-receiver-sensitivity` | `6-09`, `6-10` | 3 of 18 | `vth_cm0p80_v`, `vth_cm1p65_v`, `vth_cm2p50_v` within +/-0.2 V: the input-referred differential threshold at each of `6-10`'s three common-mode conditions (`6-09`) | met |
| `se-receiver-dp-thresholds` | `6-11` | 1 of 8 | `vth_v` 0.8-2.0 V (inside the VIH / VIL window) | met |
| `se-receiver-dm-thresholds` | `6-11` | 1 of 8 | `vth_v` 0.8-2.0 V | met |
| `dplus-pullup-tolerance` | `6-14`, `6-16` | 2 of 28 | `r_c00_ohm` >= 1425 ohm, `r_c15_ohm` <= 1575 ohm (`6-14`; `6-16` carries none -- see below) | met |

The item as a whole: `unmet / partial_coverage`, `failed_rows` empty,
`uncovered_rows` empty, the four remaining rows declared gaps (PLL
`6-01`..`6-03`, and `6-17`, the single-ended receivers' output interface,
owned by #900). The verdict moved
from `no_limits_checked` (all nine cited rows in
`failed_rows`) when #458 cited the limit-carrying reports; #864 added
`6-16` to the asserted rows without moving the item's status, since it stays
`unmet` on the declared gaps. No row flips the item to `met`.

The declared row set changed on 2026-12-22, when the operator ratified
DR-0003 Decisions 2 and 3 on #865, and no citation here moved with it. The
squelch rows `6-12` and `6-13` left the set as high-speed stretch scope. The
pull-down row `6-15` left it as a host-side load condition, which has no
pass or fail of its own; the pull-up and driver reports above were run with
that load at its nominal 15 kohm. `6-17` entered as a gap. The two
`se-receiver-*-thresholds` reports above measure each receiver's static
output levels, but their claims are scoped to `6-11`, so neither is cited
for `6-17`.

**Three disclosed limits on what "asserted" rests for**, none of which the
grader can see, recorded in [`signoff/README.md`](../../README.md)'s item 5 row:

- **`6-14` proves spanning, not the existential.** Row `6-14` needs at least
  one of the 16 trim codes inside 1425-1575 ohm at each corner. The two bounds
  the envelope grades are one-sided reachability bounds on the extreme codes
  (`r_c00_ohm >= 1425`, `r_c15_ohm <= 1575`): a ladder straddling the window
  with no code inside passes both. The in-window count is the harness trim
  analysis's (`n_in_window >= 1`), in the record, not in anything `klt`
  checks. Cited as-is (the option #458 chose); see
  `sim/tests/test_dplus_pullup.py::test_straddling_ladder_with_no_code_inside_fails_via_the_existential`.
- **`6-08`'s check is the record's harness cross-check, not an envelope
  limit.** The drive-enable / OE truth table (16 data x enable cells per
  line, 45 corners) is graded by the harness's functional bounds as
  engineering criteria -- no ratified numeric limit exists for the interface
  row -- so the envelope carries no `6-08` bound. The citation asserts the
  row from the record that measures it, exactly as the 2026-10-20 citation
  did; the limit-bearing measurements of the same report are `6-04` and
  `6-05`'s.
- **`6-16`'s check is the record's harness cross-check, not an envelope
  limit** (since #864). The pull-up control-interface row has no ratified
  number, so no request limit exists for it and none was invented: the
  citation asserts the row from record `20261221-192209-55ced69`, whose
  claim states its analog side. Enabled (`PU_EN` = VPU) the trimmed ladder
  reaches the resistance window, which is `6-14`'s own measurement in the
  same report; disabled (`PU_EN` = 0) D+ is released against the 15 kohm
  host load, `voff_d1_v` / `voff_d0_v` at or below 0.8 V at both trim
  extremes (at most 0.117 mV over the 45 corners). The 0.8 V bound is an
  engineering criterion -- the ratified single-ended receiver VIL of `6-11`,
  below which a host reads D+ low -- graded by the tb.json checks, as the
  driver's truth-table bounds are for `6-08`. The citation covers the two
  static `PU_EN` states. The frozen record groups both exclusions under the
  digital row. Only reset, attach and suspend sequencing belongs to
  `pullup-control-interface` (#859). Integration owns the 1.8 V to `VPU`
  level shift ([architecture](../../../spec/architecture.md)).
