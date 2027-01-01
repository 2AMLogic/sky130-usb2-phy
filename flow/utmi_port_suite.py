"""Expected UTMI port tests for the RTL and SDF-annotated regressions.

As a script, check the live RTL report on stdin against the signoff inventory.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Sequence

from record_projections import fv_all_passed

# Independent of the post-layout report. check:ci compares these names with the
# tests actually run by the unfiltered RTL request, including generated cases.
UTMI_PORT_TESTS = (
    "test_both_lines_low_at_a_transition_is_not_an_eop",
    "test_displaced_edges_e20_c2p0_earliest",
    "test_displaced_edges_e20_c2p0_latest",
    "test_displaced_edges_fs_100c_3v60_e20_c1p3",
    "test_displaced_edges_sf_n40c_3v00_e20_c2p0",
    "test_displaced_edges_ss_n40c_3v00_e20_c2p0",
    "test_displaced_edges_tt_27c_3v30_e20_c2p0",
    "test_displaced_edges_tt_27c_3v30_e4_c1p3",
    "test_loopback_all_ones_payload",
    "test_loopback_all_zeros_payload",
    "test_loopback_corrupted_crc_token",
    "test_loopback_max_length_bulk_payload",
    "test_loopback_stuff_before_eop_payload",
    "test_negative_control_over_advancing_link_corrupts_packet",
    "test_opmode_bypass_at_top_ports",
    "test_opmode_non_driving_at_top_ports",
    "test_pullup_enable_follows_term_select_after_two_cycles",
    "test_pullup_enable_is_held_through_suspend",
    "test_pullup_enable_through_reset_and_attach",
    "test_rx_only_all_ones_payload",
    "test_rx_only_all_zeros_payload",
    "test_rx_only_corrupted_crc_token",
    "test_rx_only_max_length_bulk_payload",
    "test_rx_only_max_length_isochronous_payload",
    "test_rx_only_stuff_before_eop_payload",
    "test_rx_only_truncated_packet",
    "test_rxd_level_in_se0_is_not_relied_on",
    "test_single_ended_displacement_within_three_cycles_is_received",
    "test_single_ended_pair_alone_recovers_nothing",
    "test_suspendm_disables_the_line_drivers",
    "test_tx_only_all_ones_payload",
    "test_tx_only_all_zeros_payload",
    "test_tx_only_corrupted_crc_token",
    "test_tx_only_max_length_bulk_payload",
    "test_tx_only_max_length_isochronous_payload",
    "test_tx_only_stuff_before_eop_payload",
    "test_tx_only_truncated_packet",
    "test_txready_is_exactly_one_utmi_cycle_per_byte",
    "test_txvalid_rising_as_a_packet_ends_loses_no_byte",
)

# The klt that runs this suite, for every driver that records a result of it.
# `klt functional-verification` needs cocotb in klt's own environment, which
# the shared worker's `klt` does not have, so this is a throwaway uvx
# environment. It is the default of `--fv-klt` (flow/run_synth_utmi_top.py)
# and of `--klt` (flow/postlayout_verify_utmi_top.py); bump both here. It is
# not the signoff grader's pin (signoff/toolchain.json), which moves on its own.
PORT_SUITE_KLT = (
    'uvx --from "klayout-tools[functional-verification]==0.10.0" --with cocotb==2.1.0 klt'
)

# cocotb test selectors. A request with a null testcase leaves cocotb free to
# honor one inherited from the caller, so a record writer must drop them.
COCOTB_SELECTORS = frozenset({"COCOTB_TEST_FILTER", "COCOTB_TESTCASE", "TESTCASE"})


def without_test_selectors(env: dict) -> dict:
    """A copy of `env` under which cocotb runs the whole module."""
    return {name: value for name, value in env.items() if name not in COCOTB_SELECTORS}


def port_suite_passed(report: dict, expected_tests: Sequence[str] = UTMI_PORT_TESTS) -> bool:
    """Require one passing result per expected name, irrespective of execution order."""
    rows = report.get("tests")
    if not isinstance(rows, list) or len(rows) != report.get("test_count"):
        return False
    passed_names = {
        row["name"] for row in rows
        if isinstance(row, dict) and isinstance(row.get("name"), str) and row.get("status") == "passed"
    }
    return (
        report.get("testbench") == "test_usb_utmi_top"
        and fv_all_passed(report)
        and len(passed_names) == len(rows) == len(expected_tests)
        and passed_names == set(expected_tests)
    )


if __name__ == "__main__":
    if not port_suite_passed(json.load(sys.stdin)):
        sys.exit("The RTL results do not cover the passing UTMI port suite in flow/utmi_port_suite.py")
