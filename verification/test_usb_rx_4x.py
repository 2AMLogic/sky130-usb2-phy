"""The FS receive path on the 4x falling-edge capture schedule (issue #841)
at 48 MHz, `rtl/usb_rx_path.v` built with `FALLING_EDGE_CAPTURE = 1` and
`EOP_SE0_MIN_CYCLES = 3` (`verification/request-usb-rx-eop-4x.json`).

Four cycles carry a bit, so of the two SE0 widths USB 2.0 fixes a 14 ns
both-low at a transition (TFST) is at most one clk_144 cycle and the 82 ns
a receiver must accept (TFEOPR) at least three; three cycles of SE0 followed
by J is an EOP and one is not. These are three tests `test_usb_rx.py` runs
at 144 MHz -- a packet's start at every sampler phase (issue #1000), the
short-EOP sweep over every oversampling phase and both ends of the rate
tolerance, and 14 ns both-low at every transition -- which take the 48 MHz
clock from the build's `FALLING_EDGE_CAPTURE`. The packet-start sweep runs
on this build and has no request of its own: the 4x schedule with the
144 MHz thresholds left in place takes an 82 ns EOP for an error. Input to
`klt functional-verification`, not a pytest module. cocotb runs the tests it
finds in this module's namespace, in the order they were bound: these three
and nothing else of `test_usb_rx`. A name that is not there fails the import
and the run with it.
"""

from test_usb_rx import (  # noqa: F401, I001  # cocotb discovery order
    test_packet_start_at_every_sampler_phase,
    test_short_eop_is_received_over_all_phases_and_rate_tolerances,
    test_se0_of_14_ns_at_a_transition_is_not_an_eop,
)
