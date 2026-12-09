import tempfile
import unittest
from pathlib import Path

from scripts.dataflow.graph import JS_ENTRIES
from scripts.code_gates import compare, dead_end_findings, findings, lowered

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


class DeadEndGateTests(unittest.TestCase):
    def test_a_function_no_entry_reaches_is_a_finding_and_a_new_one_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder in ("scripts", "tests", "scripts/templates"):
                (root / folder).mkdir(exist_ok=True)
            (root / "scripts" / "__init__.py").write_text("")
            for script in JS_ENTRIES:
                (root / script).parent.mkdir(parents=True, exist_ok=True)
                (root / script).write_text("")
            (root / "scripts" / "validate.py").write_text(
                "def used():\n    return 1\n\n\ndef forgotten():\n    return 2\n\n\n"
                "if __name__ == '__main__':\n    used()\n")
            found = dead_end_findings(root)
        self.assertEqual(found, {"DF scripts/validate.py::forgotten: dead end": 0})
        self.assertEqual(compare(found, {}), ["new (0): DF scripts/validate.py::forgotten: dead end"])
        self.assertEqual(compare(found, found), [])


if __name__ == "__main__":
    unittest.main()
