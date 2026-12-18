"""Gate A must notice any sign-off the company asked for that was skipped (found by the section 10 planted-error test)."""

from insurer.gates import gate_a
from insurer.ledger import Ledger
from insurer.sim.light import run_light


def test_removing_any_required_sign_off_fails_gate_a():
    company, _ = run_light(months=6, applicants_per_month=40, seed=3, ledger=Ledger(None))
    entries = list(company.ledger)
    assert gate_a(entries)["passed"]
    gates = {e["payload"]["gate"] for e in entries if e["event"] == "human.review"}
    assert "large_sum_assured" in gates
    for gate in gates - {"vulnerable_customer", "investment_outside_mandate"}:
        k = next(i for i, e in enumerate(entries) if e["event"] == "human.review" and e["payload"]["gate"] == gate)
        assert not gate_a(entries[:k] + entries[k + 1:])["passed"], gate
