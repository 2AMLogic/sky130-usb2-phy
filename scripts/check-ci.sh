#!/usr/bin/env bash
# Runs this repo's actual verification suite (see verification/README.md).
# Backs the `check:ci` npm script -- replaces a stub that always exited 0.
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

# Each request owns its choice of module and cases, including whole-suite runs.
unset COCOTB_TESTCASE COCOTB_TEST_FILTER TESTCASE
STATUS=0
REQUEST_GLOB='verification/request-*.json'

echo "== Layer 1/3: usbfs protocol reference + packet builders (pytest) =="
if ! python3 -m pytest verification/test_usbfs_model.py -v; then
  STATUS=1
fi

echo
echo "== Layer 2 + RTL: cocotb testbenches via klt functional-verification =="
if command -v klt >/dev/null 2>&1; then
  for request in $REQUEST_GLOB; do
    echo "-- $request --"
    if ! report=$(klt functional-verification "$request" --format json); then
      echo "FAILED: $request" >&2
      STATUS=1
    elif [[ "$request" == "verification/request-usb-utmi_top.json" ]]; then
      # Check the signoff inventory against an independent RTL simulation.
      if ! python3 flow/utmi_port_suite.py <<< "$report"; then
        STATUS=1
      fi
    fi
    printf '%s\n' "$report"
  done
else
  echo "WARNING: klt not found on PATH -- skipping cocotb/RTL testbenches" >&2
  echo "  (all RTL verification requests matching $REQUEST_GLOB)." >&2
  echo "  See docs/environment-setup.md to install the toolchain." >&2
fi

exit "$STATUS"
