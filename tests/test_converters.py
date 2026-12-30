import unittest
from power_fault_diagnosis import converters as c

class ConverterTests(unittest.TestCase):
    def test_periodic(self):
        for kind in c.PRESETS:
            b=c.preset(kind)
            for n in ([.5,1.,2.] if kind=="flyback" else [b.ratio]):
                a=b.model_copy(update={"ratio":n})
                result=c.solve(kind,a)
                self.assertLess(result["balance_error"],1e-5)
                self.assertLess(result["periodic_error"],1e-8)
                self.assertAlmostEqual(result["mean_v"],-b.target if kind=="inverting" else b.target,delta=.003)
                self.assertAlmostEqual(result["ripple_a"],result["triangular_ripple_a"],delta=.001)
                self.assertAlmostEqual(result["ripple_v"],c.solve(kind,a,512)["ripple_v"],delta=1e-6)

    def test_rejection(self):
        for kind in c.PRESETS:
            with self.assertRaises(ValueError):
                c.test_converter(kind,c.preset(kind).model_copy(update={"amps":.001}))
        with self.assertRaises(ValueError):
            c.test_converter("forward",c.preset("forward").model_copy(update={"target":6}))
        with self.assertRaises(ValueError):
            c.test_converter("boost",c.preset("boost").model_copy(update={"target":10}))

    def test_limits(self):
        for kind in c.PRESETS:
            a=c.test_converter(kind,count=10000)
            self.assertEqual(a["estimated_pass"],10000)
            self.assertEqual(c.test_converter(kind,ripple_limit_v=.001)["estimated_pass"],0)
            self.assertAlmostEqual(a["worst_estimate_v"],a["replay"]["result"]["ripple_v"],delta=.00001)
