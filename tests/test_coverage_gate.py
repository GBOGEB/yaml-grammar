"""The coverage gate must reject low, missing and unmeasured tools."""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("coverage_gate", ROOT / "smoke" / "coverage_gate.py")
GATE = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(GATE)

REPORT = """
File                            stmt   bran   cond    sub   time  total
bin/yaml-grammar-html-to-yaml   96.3   93.0   86.4   97.7   15.9   94.6
bin/yaml-grammar-to-comments   100.0    n/a    n/a  100.0    7.1  100.0
smoke/yaml_json_parity.pl       99.0   95.0   50.0  100.0   76.9   91.2

Run:          x
bin/yaml-grammar-html-to-yaml   1.0   1.0   1.0
"""


class CoverageGateTests(unittest.TestCase):
    def test_a_good_report_passes(self):
        self.assertEqual(GATE.problems(GATE.measured(REPORT)), [])

    def test_low_missing_and_empty_reports_fail(self):
        low = REPORT.replace("96.3", "94.9").replace("93.0", " n/a")
        self.assertEqual(len(GATE.problems(GATE.measured(low))), 2)
        one_gone = REPORT.replace("smoke/yaml_json_parity.pl", "smoke/other.pl")
        self.assertEqual(GATE.problems(GATE.measured(one_gone)), ["smoke/yaml_json_parity.pl: not measured"])
        self.assertEqual(len(GATE.problems(GATE.measured(""))), len(GATE.FLOORS))

    def test_a_tool_that_gains_branches_needs_a_floor(self):
        grown = REPORT.replace("100.0    n/a", "100.0   50.0", 1)
        self.assertEqual(len(GATE.problems(GATE.measured(grown))), 1)


if __name__ == "__main__":
    unittest.main()
