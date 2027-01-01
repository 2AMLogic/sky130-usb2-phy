# Environment Setup: cocotb + Icarus + Yosys + sky130A (Ubuntu / apt)

Bootstrap steps for the open-source digital flow described in
[`CLAUDE.md`](../CLAUDE.md): cocotb (verification) + Icarus Verilog
(simulation) + Yosys (synthesis) against the `sky130_fd_sc_hd` standard-cell
library, fetched via [ciel](https://github.com/fossi-foundation/ciel), all
driven through [`klt`](https://github.com/2AMLogic/klayout-tools).

This doc is intended to be followed **verbatim, from a clean shell**, on any
fresh machine or agent session, mirroring the structure of
[`2AMLogic/gf180-bandgap`'s environment-setup doc](https://github.com/2AMLogic/gf180-bandgap/blob/main/docs/environment-setup.md)
(the analog sim-harness's setup doc) for the digital side. Unlike that repo,
`2AMLogic/sky130-modexp` — the digital pattern this repo's harness is copied
from (issue #3) — has **no** `docs/environment-setup.md` of its own (its
harness was migrated wholesale from a `klayout-tools` PR rather than
bootstrapped fresh), so this is the first write-up of the digital-flow setup
steps; treat it as the reference other sky130 digital canary repos can copy.

Recorded on Ubuntu 24.04 LTS (noble), x86_64, with `sudo` access and network
access to `archive.ubuntu.com` / PyPI / GitHub. If you are on a different
OS, the package-manager commands in §1–2 are the parts to substitute; the
rest (klt invocations, PDK fetch, environment variables) is unchanged.

## 1. Versions used to validate this doc (2026-08-05)

| Tool | Version | Source |
|---|---|---|
| `klt` (klayout-tools) | 0.2.0 | `uv tool install klayout-tools` (already present on this machine) |
| Icarus Verilog | **12.0** (stable) | `apt install iverilog` (Ubuntu noble universe) |
| cocotb | 2.0.1 | `uv pip install --python <klt's tool venv> cocotb` |
| Yosys | **0.67+post** (git sha1 `b8e7da6f40ae8f552c116bf6c359b07c6533e159`) | Native Release build, GNU `/usr/bin/c++ 13.3.0`, recorded in the [UTMI top netlist](../design/netlist/usb_utmi_top.v) |
| ciel | **2.6.1** | `pip install ciel==2.6.1` (or `uvx --from ciel==2.6.1 ciel ...`) |
| sky130A PDK | open_pdks commit **`f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`** | `ciel enable` (§5), installed under `~/.ciel/sky130A` |

The sky130A hash above is the one recorded here for reproducibility; re-check
`ciel output --pdk-family sky130` (or `cat ~/.ciel/sky130A/SOURCES`) if a later session shows a different hash and
update this doc rather than silently treating a drifted PDK as equivalent.

The August install resolved cocotb 2.0.1. For a fresh install, use §3 to
select the cocotb version supported by the installed `klt` release.

## 2. Install Icarus Verilog

```bash
sudo apt-get update
sudo apt-get install -y iverilog
iverilog -V   # expect "Icarus Verilog version 12.0 (stable)"
```

(This doc does **not** recommend `apt install yosys` — see §4.)

## 3. Install `klt` with functional verification

`klt functional-verification` imports cocotb from its own Python
environment. Install the released package with its `functional-verification`
extra so uv resolves a compatible cocotb version in that environment.

```bash
uv tool install 'klayout-tools[functional-verification]'
export PATH="$(uv tool dir --bin):$PATH"
```

The USB transmit suite in §7 exercises the install under Icarus and
reports the resolved `cocotb_version`.

On a shared fleet host, run the suite from the repository root in an
isolated environment.

```bash
uvx --isolated --from 'klayout-tools[functional-verification]' \
  klt functional-verification verification/request-usb-tx.json --format json
```

### 3.1 Related: `signoff` grading needs its own pinned `klt` venv

The verification harness above runs on whatever `klt` the machine has. The
signoff gate (`python3 signoff/check.py`, see [`signoff/README.md`](../signoff/README.md))
is stricter: it hard-fails unless the `klt` on `PATH` is the *released
registry wheel* pinned in `signoff/toolchain.json` — the shared fleet `klt`
(`~/.local/bin/klt`, a git snapshot with `is_release false`) and a one-shot
`uvx --from …` invocation both fail it. Build a throwaway venv (never
host-wide, never over the shared tool) and run the gate through it — the
version-agnostic recipe and its caveats (wrong-grader false drift, the `uvx`
trap, the grader-free `--pins-only` half) live in `signoff/README.md` §
[How to re-run the grading](../signoff/README.md#how-to-re-run-the-grading);
one recipe, one home, not duplicated here.

## 4. Select the native Yosys build

Put the native Yosys build listed in §1 on your session's `PATH` and check it
with `yosys --version`. Yosys writes its build identity into the first line of
the netlist, so a different header changes the file's SHA-256. Ubuntu noble's
`apt install yosys` supplies version 0.33.

### Agent-session scratch: use `.loom/tmp/` in your worktree

In an issue worktree, put intermediate output such as comparison results and
stderr captures in `.loom/tmp/` at the worktree root. Git ignores this
directory. Keep recorded evidence separate from scratch output.

While a managed worktree exists, the guard denies writes to `.loom/tmp/` in
the main checkout. For scratch output there, use the directory printed by
`loom-daemon scratch dir <name>`. The command requires a session-provided
`CLAUDE_CODE_SESSION_ID`. If your session lacks one, use the issue worktree.

In either checkout, spell out the directory in the write target. The guard
denies a target such as `"$D/erc-old.json"` if it cannot resolve `$D`.

## 5. Fetch the sky130 PDK via ciel

```bash
pip install ciel==2.6.1
ciel --version                          # expect 2.6.1
ciel enable --pdk-family sky130 f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7
ciel output --pdk-family sky130         # confirm: f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7
cat ~/.ciel/sky130A/SOURCES             # confirm: open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7
```

This creates `~/.ciel/sky130A` / `sky130B` (symlinks into
`~/.ciel/ciel/sky130/versions/<hash>/...`) — one directory per sky130
variant, with ciel's default sky130 library set (six libraries, including
`sky130_fd_sc_hd`). This repo's digital flow uses **`sky130A`** (the
standard open-source variant carrying `sky130_fd_sc_hd`). Do not narrow
the install with ciel's `-l <library>` option: the §8 smoke test
synthesizes against `sky130_fd_sc_hd`, and an install limited to
`sky130_fd_pr` passes the §6 `klt pdk find` check yet fails §8 with
`standard-cell library 'sky130_fd_sc_hd' not found`.

The PDK root is `~/.ciel`. Do not leave a second tree from the retired
installer around: the harness and flow search `$PDK_ROOT`, then `~/.ciel`, and
refuse any tree whose `SOURCES` revision differs from the pin in
`sim/corners.json`, so a stale tree fails loudly instead of being used.

## 6. `PDK` / `PDK_ROOT` environment convention

`klt pdk find` (and `klt synthesize`) resolve the PDK via `$PDK`/`$PDK_ROOT`
first, falling back to the ciel store:

```bash
export PDK_ROOT="$(ciel path)"     # -> ~/.ciel
export PDK="sky130A"
klt pdk find --format json         # confirm "variant": "sky130A"
```

## 7. Verify the USB transmit path

From the repository root, run the cocotb suite for
[`usb_tx_serializer`](../rtl/usb_tx_serializer.v). It drives the UTMI
transmit interface and checks the emitted USB line states against the
full-speed reference model.

```bash
klt functional-verification verification/request-usb-tx.json --format json
```

The report should show `"status": "pass"`, a positive `test_count` equal
to `passed_count`, and `"failed_count": 0`.

## 8. Smoke test: `klt synthesize` against `sky130_fd_sc_hd`

From the repository root, run the committed synthesis request.

```bash
PDK=sky130A klt synthesize flow/request-synth-utmi_stub.json --format json
```

Expected: `"status": "ok"`, `"instance_count": 9`, all
`sky130_fd_sc_hd__dfrtp_1` (flip-flops only — this stub has no combinational
logic). See [`docs/baseline.md`](baseline.md) for the full recorded result.

## 9. Reproducibility checklist

- [ ] From a **new terminal**, confirm `iverilog -V` reports the expected
      Icarus version (12.0 on the Ubuntu system in §1) and
      `klt --version` prints the installed version.
- [ ] Confirm `yosys --version` reports the native build listed in §1,
      including its full git SHA.
- [ ] Confirm `klt pdk find --format json` reports `"variant": "sky130A"`
      and the pinned hash from §1/§5, not silently a different install.
- [ ] Run the §7 transmit suite from the repository root, confirm that all
      tests pass, and record the reported `cocotb_version`.
- [ ] Run the §8 synthesis smoke test from the repository root and
      confirm `"status": "ok"` with `"instance_count": 9`.

## 10. Known friction filed against `2AMLogic/klayout-tools`

- `klt synthesize` 0.2.0 crashed when Yosys omitted `sequential_area` from
  its statistics. The upstream issue closed on 2026-08-05.
  [2AMLogic/klayout-tools#560](https://github.com/2AMLogic/klayout-tools/issues/560)
