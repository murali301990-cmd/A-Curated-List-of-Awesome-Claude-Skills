import unittest

from tests.helpers import BUCK  # noqa: F401
from kcaa.tools import calc


class CalcTests(unittest.TestCase):
    def test_trace_width_ipc2221(self):
        # Reference: 1 A, 10 C rise, 1 oz external -> ~0.30 mm (~11.8 mil)
        r = calc.trace_width(1.0)
        self.assertAlmostEqual(r["width_mil"], 11.8, delta=0.3)
        internal = calc.trace_width(1.0, external=False)
        self.assertGreater(internal["width_mil"], r["width_mil"] * 2)

    def test_trace_roundtrip(self):
        w = calc.trace_width(3.0, temp_rise_c=20, copper_oz=2)["width_mm"]
        i = calc.trace_current(w, temp_rise_c=20, copper_oz=2)["max_current_a"]
        self.assertAlmostEqual(i, 3.0, delta=0.01)

    def test_trace_losses(self):
        r = calc.trace_width(2.0, length_mm=50)
        self.assertGreater(r["resistance_mohm"], 0)
        self.assertAlmostEqual(r["power_loss_mw"], 4 * r["resistance_mohm"], delta=0.1)

    def test_divider(self):
        # 5 V out, 0.8 V reference: ideal 52.5k; E96 -> 52.3k (<0.5 % error), E24 -> 51k (~2.5 %)
        r = calc.voltage_divider(5.0, 0.8, r_bottom_ohm=10_000)
        self.assertEqual(r["r_top_standard_ohm"], 52_300)
        self.assertLess(abs(r["error_pct"]), 0.5)
        coarse = calc.voltage_divider(5.0, 0.8, r_bottom_ohm=10_000, series="E24")
        self.assertEqual(coarse["r_top_standard_ohm"], 51_000)
        self.assertGreater(abs(coarse["error_pct"]), 2)

    def test_e_series(self):
        self.assertAlmostEqual(calc.nearest_e_series(4.6e3), 4.7e3)
        self.assertAlmostEqual(calc.nearest_e_series(9.8, "E12"), 10.0)

    def test_buck(self):
        r = calc.buck_converter(12, 5, 3, 570e3, ripple_ratio=0.3, efficiency=1.0)
        self.assertAlmostEqual(r["duty_cycle"], 5 / 12, places=3)
        # L = (12-5) * 0.4167 / (570k * 0.9) = 5.69 uH
        self.assertAlmostEqual(r["inductance_uh"], 5.686, delta=0.01)
        self.assertAlmostEqual(r["inductor_peak_a"], 3.45)

    def test_led(self):
        r = calc.led_resistor(5, 2.0, 10)
        self.assertEqual(r["r_standard_ohm"], 300)

    def test_validation(self):
        with self.assertRaises(ValueError):
            calc.buck_converter(5, 12, 1, 1e6)
        with self.assertRaises(ValueError):
            calc.trace_width(0)


if __name__ == "__main__":
    unittest.main()
