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
| Yosys | **0.67** (git sha1 `2d1509d1b`) | [`yowasp-yosys`](https://pypi.org/project/yowasp-yosys/) `0.67.0.0.post1190` (pip) — **not** the distro `apt install yosys` package; see §4's friction note for why |
| ciel | **2.6.1** | `pip install ciel==2.6.1` (or `uvx --from ciel==2.6.1 ciel ...`) |
| sky130A PDK | open_pdks commit **`f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`** | `ciel enable` (§5), installed under `~/.ciel/sky130A` |

The sky130A hash above is the one recorded here for reproducibility; re-check
`ciel output --pdk-family sky130` (or `cat ~/.ciel/sky130A/SOURCES`) if a later session shows a different hash and
update this doc rather than silently treating a drifted PDK as equivalent.

The August install resolved cocotb 2.0.1. Section 3.1 records a later
run with 2.1.0 on CPython 3.14.6. For a fresh install, use §3 to select
the cocotb version supported by the installed `klt` release.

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

The UTMI stub smoke test in §7 exercises the install under Icarus and
reports the resolved `cocotb_version`.

### 3.1 Recorded: unpinned cocotb on a **Python 3.14** `klt` environment (2026-09-29)

This earlier setup was measured end-to-end on Ubuntu, x86_64.

| Fact | Value |
|---|---|
| Interpreter | CPython **3.14.6** |
| `klt` | **0.6.0+ge55764df04d8** (same git rev as this machine's `uv tool install`ed `klt`) |
| Before installing cocotb | `klt functional-verification` reported `cocotb is not installed (import failed: No module named 'cocotb_tools')` and the hint `(cocotb 2.0 supports Python <= 3.13)` |
| Unpinned `uv pip install … cocotb` | resolves **cocotb 2.1.0**, installs `cocotb-2.1.0-cp314-cp314-manylinux2014_x86_64…whl` — **no version-refusal error** |
| After installing cocotb | all five `verification/request-*.json` testbenches report `"status": "pass"` (59 tests: 2 + 19 + 10 + 26 + 2, 0 failed), `"cocotb_version": "2.1.0"`, `"engine_version": "13.0"` |

That `klt` build printed the Python 3.13 hint on any `cocotb_tools` import
failure. On the date of this run, cocotb 2.1.0 declared
`requires-python >= 3.9` and shipped the CPython 3.14 wheel used above.

**How to reproduce this without touching a shared `klt` install.** On a shared
fleet host, `$(uv tool dir)/klayout-tools/` is provisioned identically across
every worker and must not be mutated. Build the equivalent environment inside
your own worktree instead — same `klt` rev, same unpinned cocotb command, only
the `--python` target differs:

```bash
# from your worktree root; everything lands under the gitignored .loom/tmp/
export UV_PYTHON_INSTALL_DIR="$PWD/.loom/tmp/uv-python"
export UV_CACHE_DIR="$PWD/.loom/tmp/uv-cache"
uv venv --python 3.14 .loom/tmp/venv314
# pin the SAME klt rev the shared tool has: see $(uv tool dir)/klayout-tools/uv-receipt.toml
uv pip install --python .loom/tmp/venv314/bin/python \
  "klayout-tools @ git+https://github.com/2AMLogic/klayout-tools.git@<rev>"
uv pip install --python .loom/tmp/venv314/bin/python cocotb   # reproduce the September install
.loom/tmp/venv314/bin/klt functional-verification verification/request-utmi_stub.json --format json
rm -rf .loom/tmp/venv314 .loom/tmp/uv-python .loom/tmp/uv-cache   # scratch, never evidence
```

### 3.2 Related: `signoff` grading needs its own pinned `klt` venv

The verification harness above runs on whatever `klt` the machine has. The
signoff gate (`python3 signoff/check.py`, see [`signoff/README.md`](../signoff/README.md))
is stricter: it hard-fails unless the `klt` on `PATH` is the *released
registry wheel* pinned in `signoff/toolchain.json` — the shared fleet `klt`
(`~/.local/bin/klt`, a git snapshot with `is_release false`) and a one-shot
`uvx --from …` invocation both fail it. Build the throwaway venv the same way
as the cocotb environment above (never host-wide, never over the shared tool)
and run the gate through it — the version-agnostic recipe and its caveats
(wrong-grader false drift, the `uvx` trap, the grader-free `--pins-only`
half) live in `signoff/README.md` §
[How to re-run the grading](../signoff/README.md#how-to-re-run-the-grading);
one recipe, one home, not duplicated here.

## 4. Install a working Yosys via `yowasp-yosys` (not `apt install yosys`)

**Do not rely on Ubuntu noble's `apt install yosys`** — it installs
**Yosys 0.33**, which is missing a `sequential_area` field in `yosys stat
-json` output that `klt synthesize` (0.2.0) unconditionally reads,
**crashing every synthesis run** with:

```
KeyError: 'sequential_area'
```

This reproduces even against `2AMLogic/sky130-modexp`'s own `modexp.v` +
its own `docs/baseline.md` recipe — it is not specific to this repo's RTL.
Filed as a generic tool-gap issue against `2AMLogic/klayout-tools`:
[2AMLogic/klayout-tools#560](https://github.com/2AMLogic/klayout-tools/issues/560),
per `CLAUDE.md`'s friction protocol. `sky130-modexp`'s `docs/baseline.md`
was itself measured against "Yosys 0.67+post" — i.e. this gap was already
latent, just not documented anywhere reproducible until now.

The fix that actually works on this machine: install
[`yowasp-yosys`](https://pypi.org/project/yowasp-yosys/), a pip-distributed,
sandboxed (WASM/`wasmtime`) build of Yosys, at the same 0.67 vintage
`sky130-modexp`'s baseline was measured against, and put it on `PATH` as
`yosys`:

```bash
pip install --user --break-system-packages yowasp-yosys
ln -sf "$(command -v yowasp-yosys)" "$(dirname "$(command -v yowasp-yosys)")/yosys"
yosys --version   # expect: "Yosys 0.67 ..."
```

This works **only** because `~/.local/bin` is first on `PATH` by default on
this machine (`echo $PATH`) — confirm that before relying on the symlink, or
`apt remove yosys` (or otherwise ensure `~/.local/bin` precedes `/usr/bin`)
if it is not.

### A `yowasp-yosys` filesystem gotcha: avoid `/tmp` for synthesis working dirs

`yowasp-yosys` runs Yosys inside a `wasmtime` WASI sandbox that preopens most
top-level host directories by absolute path **except `/tmp`**, which it
remaps to its own private per-invocation temp directory (see
`yowasp_runtime.run_wasm`). A `klt synthesize` request whose working
directory is under `/tmp` therefore fails with a confusing "script file...
No such file or directory" — the file is really there on the host, just not
visible inside the sandbox at that path. **Run `klt synthesize` from a
directory under your home directory (or elsewhere outside `/tmp`)**, not a
`/tmp` scratch dir, when using `yowasp-yosys`.

### Agent-session scratch: use `.loom/tmp/` in your worktree

Autonomous sessions (Loom sweeps, worktree-resident agents — anyone whose
cwd is an issue worktree under `.loom/worktrees/`) should put intermediate
scratch output — comparison runs between two revisions, intermediate JSON,
stderr captures — in **`.loom/tmp/` at the root of their own worktree**, not
`/tmp`. The directory is gitignored (entry `.loom/tmp/` in the repo-owned
section of `.gitignore`, #76), survives inside the worktree only, and is
throwaway: scratch is never recorded evidence (append-only evidence stays in
its own trees, e.g. `sim/*/corners/`, `flow/smoke-utmi_stub/`) and never
reaches a commit.

Why not `/tmp`: the `worktree-write-confinement` guard scans Bash write
targets statically, and a quoted redirect target containing a command
substitution with a pipe — e.g. the shape that was denied twice on
2026-09-18 (`.loom/logs/guard-decisions.log`) —
`klt erc ... > "/tmp/erc-$(echo $label|tr -d '()').json"` —
mis-tokenizes, and the truncated fragment is misresolved against the main
checkout, failing closed as `worktree-write-confinement` while a managed
worktree exists. In-worktree, fully-literal scratch targets resolve cleanly
by construction.

Worked example — comparing ERC reports between two revisions from a
worktree-resident session (note: typed-out filenames, one command per
revision, no command substitution in the write targets):

```bash
# cwd = your issue worktree root (e.g. .loom/worktrees/issue-76)
klt erc old.gds /path/to/spec.json --top top --format json > ".loom/tmp/erc-old.json" 2> ".loom/tmp/erc-old.err" || true
klt erc new.gds /path/to/spec.json --top top --format json > ".loom/tmp/erc-new.json" 2> ".loom/tmp/erc-new.err" || true
```

Rules of thumb for guard-compatible scratch writes:

1. Type out the filename per run (fully-literal targets) — simplest and
   always allowed inside your worktree.
2. If a computed component is unavoidable, declare it literally in the SAME
   command before the write — `label=OLD; ... > ".loom/tmp/erc-$label.json"`
   — so the guard's same-command resolver sees the resolved path.
3. Keep `$(...)` (especially with pipes inside) out of write targets: an
   unresolvable target fails closed even when the destination is in-worktree.

Boundary (unchanged by this convention): while any `.loom-managed` worktree
exists, sessions in the **main checkout remain confined** by
worktree-isolation — a `>.loom/tmp/...` write from the main checkout is
still denied; only worktree-resident sessions gain the scratch path.
Spelled-out literal `/tmp` targets also remain allowed as before —
`.loom/tmp/` is the sanctioned, discoverable default, not a new restriction.

Cleanup is optional and local: `rm -rf .loom/tmp/` from the owning worktree
(its contents are untracked and never enter diffs or commits).

## 5. Fetch the sky130 PDK via ciel

```bash
pip install ciel==2.6.1
ciel --version                          # expect 2.6.1
ciel enable --pdk-family sky130 -l sky130_fd_pr f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7
ciel output --pdk-family sky130         # confirm: f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7
cat ~/.ciel/sky130A/SOURCES             # confirm: open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7
```

This creates `~/.ciel/sky130A` / `sky130B` (symlinks into
`~/.ciel/ciel/sky130/versions/<hash>/...`) — one directory per sky130
variant. This repo's digital flow uses **`sky130A`** (the standard
open-source variant carrying `sky130_fd_sc_hd`).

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

## 7. Smoke test: `klt functional-verification` against `rtl/utmi_stub.v`

[`rtl/utmi_stub.v`](../rtl/utmi_stub.v) is a trivial registered pass-through
(**not** real UTMI protocol logic — see issue #3) sized only to exercise the
toolchain end-to-end.

```bash
klt functional-verification verification/request-utmi_stub.json --format json
```

Expected (abbreviated): `"status": "pass"`, `"passed_count": 2`,
`"failed_count": 0`.

## 8. Smoke test: `klt synthesize` against `sky130_fd_sc_hd`

Run from a scratch directory **outside `/tmp`** (see §4's gotcha):

```bash
mkdir -p ~/scratch/utmi_stub_synth && cd ~/scratch/utmi_stub_synth
cp /path/to/sky130-usb2-phy/rtl/utmi_stub.v .
cat > req.json <<'JSON'
{ "schema": "klt.synthesize.request/1", "engine": "yosys",
  "sources": ["utmi_stub.v"], "hdl_toplevel": "utmi_stub",
  "pdk": { "cell_library": "sky130_fd_sc_hd", "corner": "tt_025C_1v80" },
  "constraints": { "clock_period_ns": null } }
JSON
PDK=sky130A klt synthesize req.json --format json
```

Expected: `"status": "ok"`, `"instance_count": 9`, all
`sky130_fd_sc_hd__dfrtp_1` (flip-flops only — this stub has no combinational
logic). See [`docs/baseline.md`](baseline.md) for the full recorded result.

## 9. Reproducibility checklist

- [ ] From a **new terminal**, confirm `iverilog -V` reports the expected
      Icarus version (12.0 on the Ubuntu system in §1) and
      `klt --version` prints the installed version.
- [ ] Confirm `yosys --version` resolves to `~/.local/bin/yosys` (the
      `yowasp-yosys` symlink from §4), **not** `/usr/bin/yosys` — `which
      yosys` should print the `~/.local/bin` path.
- [ ] Confirm `klt pdk find --format json` reports `"variant": "sky130A"`
      and the pinned hash from §1/§5, not silently a different install.
- [ ] Run `klt functional-verification verification/request-utmi_stub.json
      --format json` from the repo root and confirm `"status": "pass"`.
      Record the reported `cocotb_version`.
- [ ] Run the §8 synthesis smoke test from a non-`/tmp` scratch directory and
      confirm `"status": "ok"` with `"instance_count": 9`.

## 10. Known friction filed against `2AMLogic/klayout-tools`

- [2AMLogic/klayout-tools#560](https://github.com/2AMLogic/klayout-tools/issues/560) —
  `klt synthesize` crashes (`KeyError: 'sequential_area'`) against Yosys
  builds whose `stat -json` output omits the sequential/combinational area
  split (e.g. Ubuntu noble's distro-packaged Yosys 0.33) — see §4. Filed
  generically (no design-specific detail) per `CLAUDE.md`'s friction
  protocol.
- [2AMLogic/klayout-tools#2610](https://github.com/2AMLogic/klayout-tools/issues/2610) —
  `klt functional-verification`'s "cocotb is not installed" message hardcodes
  a stale `(cocotb 2.0 supports Python <= 3.13)` hint, emitted on any
  `cocotb_tools` import failure regardless of the installed/available cocotb
  version — see the September measurement in §3.1. Filed generically per
  `CLAUDE.md`'s friction protocol.
