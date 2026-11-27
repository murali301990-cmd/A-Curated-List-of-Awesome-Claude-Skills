import unittest

from tests.helpers import BUCK  # noqa: F401  (sets sys.path)
from kcaa.utils import sexpr


class SExprTests(unittest.TestCase):
    def test_nested(self):
        tree = sexpr.parse('(a (b 1 2) (c "x y") (d))')
        self.assertEqual(tree, ["a", ["b", "1", "2"], ["c", "x y"], ["d"]])

    def test_escapes_and_empty_string(self):
        tree = sexpr.parse(r'(p "a \"q\" b" "")')
        self.assertEqual(tree, ["p", 'a "q" b', ""])

    def test_helpers(self):
        tree = sexpr.parse('(sym (lib_id "Device:R") (property "Reference" "R1") (property "Value" "10k"))')
        self.assertEqual(sexpr.value(tree, "lib_id"), "Device:R")
        self.assertEqual(sexpr.properties(tree), {"Reference": "R1", "Value": "10k"})
        self.assertIsNone(sexpr.value(tree, "missing"))

    def test_walk(self):
        tree = sexpr.parse("(a (x 1) (b (x 2) (c (x 3))))")
        self.assertEqual([n[1] for n in sexpr.walk(tree, "x")], ["1", "2", "3"])

    def test_errors(self):
        for bad in ["", "(a", "a)", "(a) (b)", '(a "open', "atom"]:
            with self.subTest(bad=bad), self.assertRaises(sexpr.SExprError):
                sexpr.parse(bad)


if __name__ == "__main__":
    unittest.main()
