import tempfile,unittest,os,json
from unittest.mock import patch
from pathlib import Path
import numpy as np
from power_fault_diagnosis import reliability as api
from power_fault_diagnosis.risk import Design,Distribution,sample,evaluate,summary,corners

class Reliability(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env=patch.dict(os.environ,PEFD_HOME=tmp.name)
        env.start()
        self.addCleanup(env.stop)

    def test_sampling(self):
        d=Design()
        for method in ["lhs","random","sobol"]:
            a=sample(d,128,8,method)
            self.assertTrue(np.array_equal(a["vin"],sample(d,128,8,method)["vin"]))
            self.assertGreaterEqual(a["vin"].min(),18)
        self.assertEqual(len(corners(d)["vin"]),64)
        for kind in ["normal","lognormal","truncnorm","empirical","custom","discrete"]:
            self.assertTrue(np.isfinite(Distribution(kind=kind,values=[1,2]).transform(np.array([.2,.9]))).all())

    def test_correlation(self):
        dist=Distribution(kind="normal",loc=10)
        d=Design(distributions={"vin":dist,"amps":dist},correlation=[[1,.8],[.8,1]])
        x=sample(d,10000,1,"random")
        self.assertAlmostEqual(np.corrcoef(x["vin"],x["amps"])[0,1],.8,delta=.03)
        with self.assertRaises(ValueError):
            corners(d)
        with self.assertRaises(ValueError):
            api.run_sensitivity_analysis(d)

    def test_ideal(self):
        d=Design(nominal=dict(ron=0,dcr=0,vf=0,esr=0))
        m,ok=evaluate(d,dict(vin=np.array([10,10]),amps=np.array([3,.01])))
        self.assertTrue(ok.all())
        self.assertAlmostEqual(m["duty"][0],.5)
        self.assertAlmostEqual(m["ripple"][0],(5*.5/4.7)/(8*22))
        self.assertTrue(m["dcm"][1])
        self.assertAlmostEqual(m["efficiency"][1],1)
        self.assertEqual(summary(d,dict(vin=np.array([1.])))["invalid"],1)

    def test_tools(self):
        j=api.run_monte_carlo(count=10000)
        self.assertEqual(j["done"],10000)
        self.assertIn("wilson95",j["result"])
        self.assertTrue(Path(api.generate_reliability_report(j["job_id"])["path"]).exists())
        self.assertTrue(api.diagnose_risk_sample(j["job_id"])["record_id"])
        self.assertEqual(api.run_worst_case_analysis()["samples"],1088)
        self.assertLess(api.check_design_margin()["voltage_v"],0)
        self.assertLess(api.check_component_stress(Design(ratings={"mos_v":20}))["stress"]["mos_v"]["margin"],0)
        for method in ["local","sobol","elementary"]:
            self.assertIn(api.run_sensitivity_analysis(method=method,metric="vout")["ranking"][0],["top","bottom"])
        self.assertEqual(api.optimize_robustness()["validation_seed"],43)
        self.assertNotIn("wilson95",api.run_monte_carlo(method="adaptive")["result"])

    def test_loop(self):
        r=api.analyze_loop([10,100,1000],[10,0,-12],[-90,-120,-180],"fixture")
        self.assertAlmostEqual(r["phase_margin_deg"][0]["margin"],60)
        self.assertAlmostEqual(r["gain_margin_db"][0]["margin"],12)
