import unittest
from unittest.mock import patch

import numpy as np
from power_fault_diagnosis import nonideal as n

class TestStages(unittest.TestCase):
    def test_controller_labels(self):
        for mode in ("PI", "PD", "PID", "open"):
            parts = n.Parts(closed=False) if mode=="open" else n.Parts(controller=mode)
            result = n.simulate_nonideal("boost", parts=parts, cycles=100)
            self.assertEqual(result["model"], f"ccm-{mode.lower()}-1")

    def test_template_quality(self):
        n.library.cache_clear()
        self.addCleanup(n.library.cache_clear)
        drift = np.ones((40, len(n.NAMES)))
        drift[:, 0] = np.linspace(24, 25, 40)
        stable = drift.copy()
        stable[:, 0] = 24
        obs = dict(mean_v=24, ripple_v=1)
        with patch.object(n, "run", return_value=drift):
            result = n.diagnose_converter("boost", obs)
            self.assertEqual(result["status"], "unknown")
            self.assertEqual(result["candidates"], [])
            self.assertEqual(result["excluded_templates"][0]["fault"], "nominal")
            self.assertTrue(all("error" in r for r in n.benchmark_converter("boost")["cases"]))
        n.library.cache_clear()
        with patch.object(n, "run", side_effect=[stable, stable, drift] + [stable]*16):
            result = n.diagnose_converter("boost", obs)
            self.assertEqual(result["excluded_templates"], [
                {"fault":"esr_high", "severity":.7, "reason":"unsettled voltage window"}])
            _, grid, _ = n.library("boost", n.preset("boost").model_dump_json(),
                                   n.Parts().model_dump_json())
            self.assertFalse(any(key=="esr_high" and .4<s<1 for key,s in grid))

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
