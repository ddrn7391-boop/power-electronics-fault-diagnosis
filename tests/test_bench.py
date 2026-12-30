import unittest

import numpy as np

from examples.check_bench import square_wave


class ProbeTest(unittest.TestCase):
    def test_single_sample_glitch(self):
        t = np.arange(1200) * 2e-6
        v = ((np.arange(1200) + 400) % 500 < 250).astype(float) * 3
        v[180] = -1
        r = square_wave(t, v)
        self.assertAlmostEqual(r["frequency_hz"], 1000)
        self.assertAlmostEqual(r["duty"], .5)
        self.assertEqual(r["raw_pp_v"], 4)
        self.assertEqual(r["filtered_samples"], 1)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            square_wave(np.arange(100), np.zeros(100))
