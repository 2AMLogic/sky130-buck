"""Hermetic tests for the VDRV-clamp benches (sim/harness/vdrv.py): no PDK
and no ngspice needed. They read the committed design netlist, so a schematic
edit that breaks a bench fails here before any record is attempted."""

from __future__ import annotations

import unittest
from pathlib import Path

from harness import buck, vdrv
from harness.corners import PvtPoint
from harness.report import matrix_conformance
from harness.testbench import FORBIDDEN_DIRECTIVES, directive_kind, validate_netlist


def _lines(block: str) -> list[str]:
    return [ln for ln in block.splitlines() if ln.strip() and not ln.lstrip().startswith("*")]


class DutTests(unittest.TestCase):
    def test_design_netlist_is_an_includable_block(self) -> None:
        block = vdrv.dut_block()
        self.assertTrue(block.startswith("** klt-netlist-inputs:"))
        self.assertIn(f".subckt {vdrv.DUT_SUBCKT} ", block)
        self.assertTrue(block.rstrip().endswith(".ends"))
        self.assertNotIn("\n.end\n", block)
        self.assertEqual(block, vdrv.DUT_PATH.read_text(encoding="utf-8"))

    def test_every_mosfet_is_5v_and_parsed(self) -> None:
        devices = vdrv.mos_devices()
        names = [d["name"] for d in devices]
        self.assertEqual(len(names), len(set(names)))
        self.assertIn("xm_pass", names)
        for dev in devices:
            self.assertIn(dev["kind"], ("nfet", "pfet"))
        self.assertIn(
            f"XM_PASS {' '.join(devices[[d['name'] for d in devices].index('xm_pass')][k] for k in 'dgsb')}"
            " sky130_fd_pr__pfet_g5v0d10v5",
            vdrv.dut_block(),
        )
        # no core device anywhere in the DUT
        self.assertNotIn("_01v8", vdrv.dut_block())

    def test_sha256_tracks_the_file(self) -> None:
        import hashlib
        self.assertEqual(vdrv.dut_sha256(), hashlib.sha256(vdrv.dut_block().encode()).hexdigest())


class PortOrderTests(unittest.TestCase):
    """The bench must bind each DUT pin to the node of the same name: a
    positional swap forces the supply onto the clamp's output."""

    def test_instance_order_is_the_subckt_order(self) -> None:
        header = next(ln for ln in vdrv.dut_block().splitlines()
                      if ln.startswith(f".subckt {vdrv.DUT_SUBCKT} "))
        ports = [p.lower() for p in header.split()[2:]]
        for slug, build in vdrv.EXPERIMENTS.items():
            with self.subTest(slug=slug):
                body = build().captured_netlist().decode().split(".ends\n", 1)[1]
                xdut = next(ln for ln in body.splitlines() if ln.startswith("Xdut "))
                self.assertEqual(xdut.split()[1:-1], ports)
                self.assertIn("\nVvin vin 0 ", "\n" + body)

    def test_ports_follow_a_reorder_and_refuse_a_rename(self) -> None:
        self.assertEqual(vdrv.dut_ports(".subckt vdrv_clamp VIN VDRV VREF\n.ends\n"),
                         ("vin", "vdrv", "vref"))
        with self.assertRaises(ValueError):
            vdrv.dut_ports(".subckt vdrv_clamp VOUT VREF VIN\n.ends\n")

    def test_mosfet_parse_fails_closed(self) -> None:
        good = "XA d g s b sky130_fd_pr__nfet_g5v0d10v5 L=1\n+ W=2\n"
        self.assertEqual([d["name"] for d in vdrv.mos_devices(good)], ["xa"])
        for bad in ("XB d g s b sky130_fd_pr__nfet_01v8 L=1\n", "M1 d g s b model L=1\n"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                vdrv.mos_devices(good + bad)


class FragmentTests(unittest.TestCase):
    def test_fragment_is_the_dut_verbatim_then_stimulus(self) -> None:
        dut = vdrv.dut_block().rstrip("\n")
        for slug, build in vdrv.EXPERIMENTS.items():
            with self.subTest(slug=slug):
                tb = build()
                text = tb.captured_netlist().decode()
                self.assertTrue(text.startswith(dut + "\n"))
                self.assertEqual(text.count(".subckt "), 1)

    def test_fragment_discipline(self) -> None:
        for slug, build in vdrv.EXPERIMENTS.items():
            with self.subTest(slug=slug):
                tb = build()
                validate_netlist(tb)  # raises on a forbidden directive or reserved param
                body = tb.captured_netlist().decode().split(".ends\n", 1)[1]
                for line in _lines(body):
                    self.assertNotIn(directive_kind(line.split()[0]), FORBIDDEN_DIRECTIVES)

    def test_measurements_and_checks_agree(self) -> None:
        for slug, build in vdrv.EXPERIMENTS.items():
            with self.subTest(slug=slug):
                tb = build()
                self.assertTrue(tb.measure)
                for name, expr in tb.measure.items():
                    self.assertTrue(name.replace("_", "").isalnum(), name)
                    self.assertEqual(name, name.lower())
                    self.assertTrue(expr.strip())
                self.assertEqual(len(tb.measure), len(set(tb.measure)))
                # every check names a measurement the bench takes (a row
                # nothing measures would be skipped silently by the grader)
                self.assertTrue(set(tb.checks) <= set(tb.measure), set(tb.checks) - set(tb.measure))
                self.assertGreaterEqual(len(tb.checks), 4 * 2 * len(vdrv.mos_devices()))

    def test_control_block_reads_measurements_in_order(self) -> None:
        # the runner's own `let m_<name> = <expression>` lines come after the
        # analyses, so each expression must name a meas id or a vector the
        # analyses created before any `meas`
        for slug, build in vdrv.EXPERIMENTS.items():
            with self.subTest(slug=slug):
                tb = build()
                lets = [ln.split()[1] for ln in tb.analyses if ln.startswith("let ")]
                meas = [ln.split()[2] for ln in tb.analyses if ln.startswith("meas ")]
                first_meas = next((i for i, ln in enumerate(tb.analyses) if ln.startswith("meas ")), len(tb.analyses))
                for ln in tb.analyses[:first_meas]:
                    if ln.startswith("meas "):
                        self.fail("a meas precedes a let")
                for name, expr in tb.measure.items():
                    token = expr.lstrip("-")
                    # an `op` bench reads node voltages directly
                    self.assertTrue(token in lets or token in meas or token.startswith(("v(", "i(")), (name, expr))
                    if token in lets:
                        idx = next(i for i, ln in enumerate(tb.analyses) if ln.startswith(f"let {token} "))
                        self.assertLess(idx, first_meas, f"{name}: {token} defined after a meas")


class TerminalTests(unittest.TestCase):
    def test_terminal_vectors_and_checks(self) -> None:
        devices = vdrv.mos_devices()
        lines, exprs = vdrv.terminal_lines(devices[0], "tran", 1e-6, 2e-6)
        meas_ids = [ln.split()[2] for ln in lines if ln.startswith("meas ")]
        self.assertEqual(sorted(exprs.values()), sorted(meas_ids))
        self.assertEqual(len(meas_ids), 8)
        self.assertIn(" FROM=1e-06 TO=2e-06", lines[1])
        op_lines, op_exprs = vdrv.terminal_lines(devices[0], "op", None, None)
        self.assertEqual(len(op_lines), 4)
        checks = vdrv.terminal_checks(devices)
        self.assertEqual(len(checks), 8 * len(devices))
        self.assertEqual(checks["xm_pass_vgs_min"], {"min": -5.5})
        self.assertEqual(checks["xm_pass_vgs_max"], {"max": 0.0})
        self.assertEqual(checks["xm_biasn1_vds_max"], {"max": 11.0})
        self.assertEqual(checks["xm_biasn1_vbs_min"], {"min": -5.5})
        self.assertEqual(checks["xm_tail_vgd_max"], {"max": 5.5})

    def test_port_and_ground_nodes(self) -> None:
        dev = vdrv.mos_devices()
        pass_dev = next(d for d in dev if d["name"] == "xm_pass")
        self.assertEqual(vdrv._node(pass_dev, "d"), "v(vdrv)")
        self.assertEqual(vdrv._node(pass_dev, "s"), "v(vin)")
        self.assertEqual(vdrv._node(pass_dev, "g"), "v(xdut.ea_out)")
        gnd = {"name": "x", "d": "0", "g": "0", "s": "0", "b": "0", "kind": "nfet"}
        self.assertEqual(vdrv._node(gnd, "d"), "0")


class GridTests(unittest.TestCase):
    def test_grids_and_axes(self) -> None:
        expected = {
            "rail-dc": (60, buck.VIN_POINTS_V),
            "rail-pulse": (60, buck.VIN_POINTS_V),
            "rail-pulse-ls": (30, (3.0, 5.5)),
            "vin-startup": (60, buck.VIN_POINTS_V),
            "vin-step": (15, (5.5,)),
        }
        for slug, (n, axis) in expected.items():
            with self.subTest(slug=slug):
                points = vdrv.grid_for(slug)
                self.assertEqual(len(points), n)
                self.assertEqual(sorted({p.vdd for p in points}), sorted(axis))
                for p in points:
                    self.assertIsInstance(p, PvtPoint)
                tb = vdrv.EXPERIMENTS[slug]()
                matrix = matrix_conformance(tb, points, vdrv.AXIS_VIN[slug])
                self.assertTrue(matrix["full"], matrix["missing"])
                # the generic nominal +/- 10 % rule would call these subsets
                self.assertFalse(matrix_conformance(tb, points)["full"])
        self.assertEqual(len(vdrv.grid_for("rail-dc", ["tt", "ss"])), 24)

    def test_unknown_experiment(self) -> None:
        with self.assertRaises(KeyError):
            vdrv.grid_for("nope")


class RailChecksTests(unittest.TestCase):
    def test_no_rail_floor_on_a_ramp_from_zero(self) -> None:
        self.assertNotIn("vdrv_min_v", vdrv.EXPERIMENTS["vin-startup"]().checks)
        self.assertIn("vdrv_min_v", vdrv.EXPERIMENTS["vin-step"]().checks)

    def test_bounds_are_the_spec_and_dr_numbers(self) -> None:
        rows = vdrv.rail_checks()
        self.assertEqual(rows["vdrv_dc_v"], {"max": 5.0, "description": rows["vdrv_dc_v"]["description"]})
        self.assertEqual(rows["vdrv_max_v"]["max"], 5.5)
        self.assertEqual(rows["vdrv_peak_v"]["max"], 5.5)
        self.assertEqual(rows["iq_a"]["max"], vdrv.IQ_BOUND_A - vdrv.IQ_ALLOCATED_A)
        self.assertAlmostEqual(rows["iq_a"]["max"], 2e-6)


if __name__ == "__main__":
    unittest.main()
