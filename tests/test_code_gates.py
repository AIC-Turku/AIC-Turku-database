import unittest

from scripts.code_gates import compare, findings, lowered

_BODY = """
def {name}(rows):
    total = 0
    for row in rows:
        if row.get("value") is not None:
            total += row["value"] * row.get("weight", 1)
    return round(total / max(len(rows), 1), 3)
"""


class CodeGatesTests(unittest.TestCase):
    def test_identical_bodies_in_two_files_are_a_finding(self) -> None:
        found = findings({"scripts/a.py": _BODY.format(name="mean_a"), "scripts/b.py": _BODY.format(name="mean_b")})
        self.assertTrue(any(key.startswith("G5 ") and "mean_a" in key and "mean_b" in key for key in found))

    def test_distinct_code_has_no_finding(self) -> None:
        self.assertEqual(findings({"scripts/a.py": "def f(x):\n    return x + 1\n"}), {})

    def test_new_and_grown_findings_fail(self) -> None:
        self.assertEqual(compare({"k": 5}, {"k": 5}), [])
        self.assertEqual(compare({"k": 5, "n": 1}, {"k": 5}), ["new (1): n"])
        self.assertEqual(compare({"k": 6}, {"k": 5}), ["grew from 5 to 6: k"])

    def test_a_fixed_or_smaller_finding_asks_for_a_lower_baseline(self) -> None:
        self.assertEqual(len(compare({"k": 4}, {"k": 5})), 1)
        self.assertEqual(len(compare({}, {"k": 5})), 1)

    def test_lowering_never_adds_or_raises(self) -> None:
        self.assertEqual(lowered({"k": 3, "new": 9, "up": 7}, {"k": 5, "gone": 2, "up": 4}), {"k": 3, "up": 4})


if __name__ == "__main__":
    unittest.main()
