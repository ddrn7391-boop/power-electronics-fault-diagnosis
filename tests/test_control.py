import unittest
import ast
from pathlib import Path
import numpy as np
from power_fault_diagnosis.stability import linearize,Parts,preset,compare_controllers

class Control(unittest.TestCase):
    def test_export(self):
        lines=[s for s in Path("matlab/verify_control.m").read_text().splitlines() if s.strip().startswith("'")]
        self.assertEqual(len(lines),24)
        for line in lines:
            name,*fields=line.strip().rstrip(";").split(", ")
            k,c,point=ast.literal_eval(name).split("_")
            def matrix(s):
                return np.array([list(map(float,r.split())) for r in s[1:-1].split(";")])
            F,B,T,rho=map(matrix,fields)
            actual=linearize(k,preset(k),Parts(controller=c),1 if point=="before" else 1.15)[0]
            self.assertAlmostEqual(actual["radius"],rho.item(),places=6)
            self.assertAlmostEqual(max(abs(np.linalg.eigvals(F+B@np.array([[0,0,1,0,0]])))),rho.item())
            self.assertAlmostEqual(T.item(),1e-5)

    def test_unstable(self):
        r,_=linearize("boost",preset("boost"),Parts(ki=500),1)
        self.assertEqual(r["verdict"],"unstable")

    def test_compare(self):
        r=compare_controllers("forward")
        self.assertLess(abs(r["PI"]["final_error_pct"]),abs(r["PD"]["final_error_pct"]))
        self.assertTrue(r["PID"]["after"]["phase_margin_hz_deg"])
