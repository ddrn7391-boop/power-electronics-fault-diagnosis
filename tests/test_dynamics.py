import math
import unittest

from power_fault_diagnosis.dynamics import simulate_modes, simulate_flyback_rcd
from power_fault_diagnosis.nonideal import Parts, simulate_nonideal


class Dynamics(unittest.TestCase):
    def test_boundary(self):
        boundary = 0.16763180110480932
        for offset, mode in [(-1e-5, "DCM"), (0, "BCM"), (1e-5, "CCM")]:
            r = simulate_modes("forward", load_factor=boundary + offset, cycles=200)
            self.assertEqual(r["final"]["mode"], mode)

    def test_modes(self):
        for kind in ("boost", "forward", "flyback", "inverting"):
            with self.subTest(kind=kind):
                r = simulate_modes(kind, load_factor=0.1)
                self.assertEqual(r["before"]["mode"], "CCM")
                self.assertEqual(r["final"]["mode"], "DCM")
                self.assertEqual(r["final"]["end_a"], 0.0)
                self.assertGreater(r["final"]["idle_fraction"], 0.0)
                self.assertEqual(sum(r["counts"].values()), 1200)
                ref = simulate_nonideal(kind, cycles=1200)["before"]
                self.assertAlmostEqual(r["before"]["mean_v"], ref["mean_v"], delta=0.01)

    def test_lossless_ring(self):
        r = simulate_flyback_rcd(enabled=False, winding_ohm=0)
        self.assertAlmostEqual(r["overshoot_v"], 2 * math.sqrt(1e-6 / 120e-12), places=5)
        self.assertEqual(r["diode_charge_c"], 0.0)

    def test_rcd(self):
        for enabled, expected in [(False, 218.81722844), (True, 63.03939815)]:
            r = simulate_flyback_rcd(enabled=enabled)
            self.assertAlmostEqual(r["peak_vds_v"], expected, delta=0.001)
            self.assertEqual(len(r["trace"]["time_s"]), 241)
        self.assertAlmostEqual(r["end_clamp_v"], 37.68032034, delta=0.001)
        self.assertGreater(r["bleed_energy_j"], 0.0)
        self.assertGreater(r["diode_charge_c"], 0.0)

    def test_limits(self):
        with self.assertRaises(ValueError):
            simulate_flyback_rcd(parasitic_f=0)
        with self.assertRaises(ValueError):
            simulate_modes("forward", parts=Parts(closed=False), load_factor=0)
