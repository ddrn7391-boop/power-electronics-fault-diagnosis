import unittest
from power_fault_diagnosis import nonideal as n

class TestStages(unittest.TestCase):
    def test_pi(self):
        for k in ("forward","flyback","boost","inverting"):
            a=n.simulate_nonideal(k,load_factor=1.15,cycles=4800)
            self.assertTrue(a["steady_window"])
            self.assertLess(abs(abs(a["final"]["mean_v"])/a["stage"]["target"]-1),.01)
            self.assertGreater(a["final"]["switch_w"],0)
            self.assertEqual(a["final"]["clamp_w"]>0,n.isolated(k))
            nominal=n.simulate_nonideal(k)["final"]
            high=n.simulate_nonideal(k,parts=n.Parts(esr=.08))["final"]
            self.assertGreater(high["ripple_v"],nominal["ripple_v"])

    def test_losses(self):
        with self.assertRaises(ValueError):
            n.simulate_nonideal("boost",parts=n.Parts(leakage_h=1e-6))
        a=n.simulate_nonideal("flyback")["final"]
        b=n.simulate_nonideal("flyback",parts=n.Parts(leakage_h=2e-6,fall_s=60e-9))["final"]
        self.assertAlmostEqual(b["clamp_w"],2*a["clamp_w"])
        self.assertGreater(b["switch_w"],a["switch_w"])
        self.assertLess(b["efficiency"],a["efficiency"])

    def test_identifiability(self):
        cases=n.benchmark_converter("flyback",seed=995)["cases"]
        results={r["truth"]:r for r in cases}
        self.assertNotEqual(results["leakage_high"]["wave"],"leakage_high")
        self.assertEqual(results["leakage_high"]["with_losses"],"leakage_high")
        self.assertEqual(results["esr_high"]["wave"],"esr_high")
