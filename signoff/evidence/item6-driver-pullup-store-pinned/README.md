# Item 6 driver and D+ pull-up citations: store-pinned `klt yield` reports

The ten `*.yield.json` files here are the `klt yield` reports of the
driver-matching-mismatch and D+ pull-up mismatch campaigns, committed so the
signoff grader can read their verdicts offline. They are the stored bytes,
unchanged: each was fetched from the fleet artifact store through its
committed `manifests/artifacts/*.manifest.json` and hashes to that
manifest's recorded sha256 for the entry (`check.py` re-hashes every one on
each run; a hand-edited report fails the gate and is not re-pinnable).
**No new simulation was run and no report was re-derived.**

- **Why this exists**: issue #331. Both campaigns were recorded (four
  driver corners, one pull-up record) but their yield bytes stayed in the
  store, so `spec_rows."6.analog"` rows `6-06` and `6-14` sat in
  `uncovered_rows` while no released grader took a citation whose samples
  document was not in git. klayout-tools#5963 (released in klt 0.10.0)
  settled the shape per the operator ruling of 2026-11-17: the small
  report stays **file-backed and committed** -- the verdict is read from it
  -- and only the large companion (the Monte Carlo samples document) is
  **store-pinned**, through the sha256 the committed store manifest records
  for it. The grade is a pure function of the git tree: no broker is
  contacted and no bytes are re-hashed from the store at grade time.
- **Fetched**: 2026-12-07 with the pinned grader wheel
  `klayout-tools==0.10.0`, `klt artifact get MANIFEST#NAME -o FILE`, which
  writes a file only when its recomputed sha256 matches the manifest and the
  key. The store manifest's producer versions differ per record (klt
  `0.9.2.dev…`, `0.9.3.dev…`, `0.8.1.dev…`); producer and grader are pinned
  separately, exactly as for the receiver reports.

## Provenance

| Committed report | Row | Record (campaign record) | Store entry `NAME` | Report sha256 (store manifest = committed bytes) | Samples entry sha256 (the manifest's `content_hash` pin) |
|---|---|---|---|---|---|
| `match-tt.yield.json` | `6-06` | `20261115-040553-f76df63` ([record](../../../sim/driver-matching-mismatch/records/20261115-040553-f76df63.md)) | `driver-matching-mismatch/20261115-040553-f76df63/match-tt.yield.json` | `f9c17869947779ff4fff9092f13ff35729f41f79c8a769dfb930e2c855b97320` | `cc8d3576ee073228d5719f22369c2c123d15afe9381b4cf22804e18dfff7d89b` |
| `xover-tt.yield.json` | `6-06` | `20261115-040553-f76df63` | `driver-matching-mismatch/20261115-040553-f76df63/xover-tt.yield.json` | `01a3baceb10110193f04957dde324d9c6136e250190fbfa16302ac414c2eec55` | `9bf2bde8413a4f5fa59481cc5ce8c46d967142e32533c27c868996b9095b94b3` |
| `match-sf40v36.yield.json` | `6-06` | `20261115-064022-f76df63` ([record](../../../sim/driver-matching-mismatch/records/20261115-064022-f76df63.md)) | `driver-matching-mismatch/20261115-064022-f76df63/match-sf40v36.yield.json` | `1879442dcd9d723962a150424e9395f2cd41183585166336db39476ab2e37183` | `4707b55b1c8ec4aedd66d6b316970d0100f993a36e67cb6f618aab893359c19a` |
| `xover-sf40v36.yield.json` | `6-06` | `20261115-064022-f76df63` | `driver-matching-mismatch/20261115-064022-f76df63/xover-sf40v36.yield.json` | `1cdc9f0a60d5c72aaefadaee3ddb809528088857ac0ee26093d2a77049fd4b0a` | `de7322214f3047799491b20dfe65137ae7cd37b8cb8d9ffdfaa4054a825ec32e` |
| `match-fs100v30.yield.json` | `6-06` | `20261115-141134-38bdad2` ([record](../../../sim/driver-matching-mismatch/records/20261115-141134-38bdad2.md)) | `driver-matching-mismatch/20261115-141134-38bdad2/match-fs100v30.yield.json` | `55fdef760aee05b612d5f3c1ae6c48bfc283576cbd5cb073ef57b3557e5f98c2` | `f0cd7f0505697f7610b02d99f9375c8c806256c98096400c3167d47b3d8371e8` |
| `xover-fs100v30.yield.json` | `6-06` | `20261115-141134-38bdad2` | `driver-matching-mismatch/20261115-141134-38bdad2/xover-fs100v30.yield.json` | `175ca4bdf0d4ed11ae8b935e48710352df03259d3577ce77917f3fc8e9f44ada` | `6316ddb4f63ab8fe684a9452a6109d899a049b3c8d70dd94086d214dffca96ed` |
| `match-fs100v36.yield.json` | `6-06` | `20261115-172039-45b6298` ([record](../../../sim/driver-matching-mismatch/records/20261115-172039-45b6298.md)) | `driver-matching-mismatch/20261115-172039-45b6298/match-fs100v36.yield.json` | `848d5217df08f04c51e13ed9a8ba69019380b0d163f5ad404cf408d92378b4bc` | `9357874a5f316af69d6f276e3d29f909e4849cf4de311da5951f0bf6a11e6073` |
| `xover-fs100v36.yield.json` | `6-06` | `20261115-172039-45b6298` | `driver-matching-mismatch/20261115-172039-45b6298/xover-fs100v36.yield.json` | `1782778196c5787fe4c060a716d7b28ca98d907f280a19f117de616e42e9fecc` | `a0f0f21b1e52c823ae80f821691d7038cecb1728a748a4aceec2df69b3b83c26` |
| `pu-tt.yield.json` | `6-14` | `20261029-123112-2573ff3` ([record](../../../sim/dplus-pullup-mismatch/records/20261029-123112-2573ff3.md)) | `dplus-pullup-mismatch/20261029-123112-2573ff3/pu-tt.yield.json` | `137b3e76e0c7d1f705e090cece06c6d46d514be53cd97c7d1ee7e3f5b30bcec0` | `2428d1cec718b5cf729d7f573eab7028936e76d77c8973749b6ecd01325e7c59` |
| `pu-binding.yield.json` | `6-14` | `20261029-123112-2573ff3` | `dplus-pullup-mismatch/20261029-123112-2573ff3/pu-binding.yield.json` | `95166516ee15ac92a7b439a8914dbdba2f587f6245434bcfb7b037e16457be9f` | `045ffba6e1111ee446fc1111691dc03d4e86a2c3e8be2816dd600dcef62c9c77` |

Newest complete record per corner, as the records name them. The two
superseded driver records are deliberately not cited: `…123039-38bdad2`
lists no yield reports, and `…150101-45b6298` precedes `…172039-45b6298`
(its `match` report is byte-identical; its `xover` report is not).

## What is committed, and what is not

Only the ten small verdict envelopes (7-17 kB each) are committed, as
signoff evidence. The samples documents (~18-570 kB each), the limits
files, the SPICE decks, the per-sample `klt sim` reports and the batch
records stay in the artifact store under their manifests
([`manifests/artifacts/README.md`](../../../manifests/artifacts/README.md));
nothing about the store layout changed. This directory is the one place the
store convention's "git keeps only the manifests" sentence does not hold --
the narrow exception #331 ratified for signoff, recorded here and in
[`signoff/README.md`](../../README.md)'s item 6 row because that README is
append-only evidence and is not edited; a run record still commits no bytes.
Each report's `samples` and `limits` fields still name its companions by the
bare file names the run used, so those references resolve only inside the
store -- that is the case the store pin exists for.

## Re-verify against the store

Needs `$KLT_ARTIFACT_BROKER` and the pinned wheel; the gate itself never
does. From the repository root:

```bash
VER=$(python3 -c 'import json;print(json.load(open("signoff/toolchain.json"))["klt"]["package_version"])')
python3 - "$VER" <<'EOF'
import json, subprocess, sys
from pathlib import Path
ver = sys.argv[1]
for cite in json.load(open("signoff/block-manifest.json"))["evidence"]["6.analog"]:
    if "artifact_manifest" not in cite:
        continue  # the receiver reports carry committed samples instead
    stored = cite["artifact_member"].replace(".samples.json", ".yield.json")
    ref = f"{cite['artifact_manifest']}#{stored}"
    got = subprocess.run(["uvx", "--from", f"klayout-tools=={ver}", "klt", "artifact", "get", ref, "-o", "-"],
                         capture_output=True, check=True).stdout
    committed = Path(cite["file"]).read_bytes()
    print(("ok  " if got == committed else "DIFF"), cite["file"], "<-", ref)
EOF
```

Offline, `python3 signoff/check.py --pins-only` is the same check reduced
to its structural form: it re-hashes each committed report against its
store manifest's recorded sha256 and each citation's `content_hash` against
the recorded samples sha256.

## Citation

`signoff/block-manifest.json` `evidence."6.analog"` cites each report as

```json
{
  "file": "signoff/evidence/item6-driver-pullup-store-pinned/match-tt.yield.json",
  "artifact_manifest": "manifests/artifacts/driver-matching-mismatch-20261115-040553-f76df63.manifest.json",
  "artifact_member": "driver-matching-mismatch/20261115-040553-f76df63/match-tt.samples.json",
  "content_hash": "sha256:cc8d3576ee073228d5719f22369c2c123d15afe9381b4cf22804e18dfff7d89b",
  "rows": ["6-06"]
}
```

`artifact_member` is the full store name of the **samples** entry, and
`content_hash` is that entry's recorded sha256 -- the pin the grader
compares, with `content_hash_basis: "artifact_manifest"` and
`input_verified: null` in the report (the samples bytes were not re-hashed;
`klt artifact get`/`verify` remains the byte-level check). The six receiver
citations keep their committed-samples form and `input_verified: true`.

## Observed (per report, as graded by klt 0.10.0)

n = 400 per corner, seed 166, confidence 0.95, target yield 0.99, unless
the row says otherwise. Every limit is the ratified one; nothing was relaxed.

| Report | Corner | `status` | Measurements | Empirical yield | Sample size | Negative control | Graded |
|---|---|---|---|---|---|---|---|
| `match-tt` | tt | pass | 4 rise/fall ratios, 0.9-1.1 | 1.0 each | sufficient | detected | met |
| `xover-tt` | tt | pass | `vcross_rise_v`, `vcross_fall_v`, 1.3-2.0 V | 1.0 each | sufficient | detected | met |
| `match-sf40v36` | sf / -40 C / 3.6 V | fail | 4 rise/fall ratios, 0.9-1.1 | 0.8725-0.895 | insufficient | detected | unmet, `check_failed` |
| `xover-sf40v36` | sf / -40 C / 3.6 V | pass | `vcross_rise_v`, `vcross_fall_v` | 1.0 each | sufficient | **not_detected** | unmet, `negative_control_not_detected` |
| `match-fs100v30` | fs / 100 C / 3.0 V | fail | 4 rise/fall ratios, 0.9-1.1 | 0.99-0.9925 | insufficient | detected | unmet, `check_failed` |
| `xover-fs100v30` | fs / 100 C / 3.0 V | pass | `vcross_rise_v`, `vcross_fall_v` | 1.0 each | sufficient | detected | met |
| `match-fs100v36` | fs / 100 C / 3.6 V | pass | 4 rise/fall ratios, 0.9-1.1 | 1.0 each | sufficient | detected | met |
| `xover-fs100v36` | fs / 100 C / 3.6 V | fail | `vcross_rise_v` 0.6675, `vcross_fall_v` 0.655 | -- | insufficient | **not_detected** | unmet, `check_failed` |
| `pu-tt` | tt | pass | `best_err_ohm` <= 75, `n_in_window` >= 1 | 1.0 each | sufficient | detected | met |
| `pu-binding` | ff / 100 C / 3.3 V | pass | `best_err_ohm` <= 75, `n_in_window` >= 1 | 1.0 each | sufficient | detected | met |

The item as a whole: `unmet / check_failed`, `uncovered_rows` empty,
`failed_rows` empty, `failed_citations` the four reports marked unmet
above. A row leaves `uncovered_rows` once a passing citation asserts it;
covering a row is not passing it. The failures are the campaign records'
own, recorded as evidence of failure (#307 owns the sf40v36 crossover
control question); the sf40v36 control investigation and every fleet rerun
are out of #331's scope.
