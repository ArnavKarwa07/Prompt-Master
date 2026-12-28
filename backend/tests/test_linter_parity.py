"""Cross-language parity test using the shared fixture checked by frontend/tests/regression.mjs."""
import json
from pathlib import Path

import pytest

from promptmaster.analysis.linter import lint_prompt

FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "linter_parity.json"
CASES = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_linter_matches_shared_parity_fixture(case):
    report = lint_prompt(
        case["prompt"],
        objective=case.get("objective"),
        declared_variables=case.get("declared_variables"),
        task_type=case.get("task_type"),
    )
    if "expected_score" in case:
        assert report.structural_score == case["expected_score"]
    for req in case.get("must_have", []):
        matched = [
            f
            for f in report.findings
            if f.rule == req["rule"]
            and ("severity" not in req or f.severity == req["severity"])
            and ("kind" not in req or f.kind == req["kind"])
        ]
        assert matched, f"{case['name']}: expected {req!r} in {[(f.rule, f.severity, f.kind) for f in report.findings]}"
    rules = {f.rule for f in report.findings}
    for rule in case.get("must_not_have_rules", []):
        assert rule not in rules, f"{case['name']}: unexpected rule {rule!r} in {sorted(rules)}"
    if "expect_has_injection_risk" in case:
        assert report.has_injection_risk is case["expect_has_injection_risk"]
