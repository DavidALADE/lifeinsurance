"""Section 11: what each agent did, as published for the How it's run page's Agents view."""

import json
import re

from insurer.ledger import Ledger
from insurer.sim.activity import agent_activity
from insurer.sim.nightly import run_nightly

LAUNCH = "2026-12-18"
VISITOR = {"id": "V-00000000000000aa", "issued_at": LAUNCH, "start_date": LAUNCH, "end_date": "2051-12-18",
           "age_next_birthday": 31, "smoker": False, "occupation_class": 1, "sum_assured": 250000, "term_years": 25,
           "monthly_premium": 30.77, "rating_multiplier": 1.0, "underwriting_outcome": "standard",
           "basis": "ONS-2023-25-BUY", "status": "in_force", "closure": None, "claim": None}


def night(tmp_path, today="2027-01-01"):
    ledger = Ledger(tmp_path / "ledger.jsonl")
    run_nightly([VISITOR], LAUNCH, today, applicants_per_month=40, ledger=ledger)
    return list(Ledger(tmp_path / "ledger.jsonl"))


def test_every_working_agent_appears_with_its_decisions_and_owner(tmp_path):
    entries = night(tmp_path)
    a = agent_activity(entries)
    decided = {e["actor"] for e in entries if e["event"] == "agent.decision"}
    assert set(a["agents"]) == decided
    for name in ("sales", "medical_intake", "underwriting", "pricing", "onboarding", "customer_service", "investment",
                 "actuarial", "finance", "risk_compliance", "internal_audit"):
        ag = a["agents"][name]
        assert ag["decisions"] == sum(1 for e in entries if e["event"] == "agent.decision" and e["actor"] == name)
        assert ag["owner"] and ag["recent"] and len(ag["recent"]) <= 20
        assert ag["recent"][0]["month"] == a["simulated_month"]  # newest first
        assert all(r["reasons"] for r in ag["recent"])


def test_each_decision_points_to_its_ledger_entry(tmp_path):
    entries = night(tmp_path)
    by_seq = {e["seq"]: e for e in entries}
    for ag in agent_activity(entries)["agents"].values():
        for r in ag["recent"]:
            e = by_seq[r["ledger_seq"]]
            assert e["event"] == "agent.decision" and e["case_id"] == r["case"] and e["payload"]["reasons"] == r["reasons"]


def test_sign_offs_are_joined_to_the_decision_they_check(tmp_path):
    entries = night(tmp_path)
    a = agent_activity(entries)
    gates = sum(1 for e in entries if e["event"] == "gate.opened")
    assert gates and sum(ag["sent_for_sign_off"] for ag in a["agents"].values()) == gates
    signed = [s for ag in a["agents"].values() for r in ag["recent_sign_offs"] for s in r["sign_offs"]]
    assert signed and all(s["signed_by"] and s["by"] == "simulated_human" for s in signed)
    assert sum(sum(v.values()) for v in a["reviewers"].values()) == 2 * sum(
        1 for e in entries if e["event"] in ("human.review", "review.refused"))


def test_nothing_from_the_health_vault_or_a_real_identity_is_published(tmp_path):
    entries = night(tmp_path)
    text = json.dumps(agent_activity(entries))
    vault_reads = [e for e in entries if e["event"] in ("vault.write", "vault.read")]
    assert vault_reads
    for word in ("health_answers", "declaration", "date_of_birth", "postcode", "email", "phone"):
        assert word not in text
    # Every case is a synthetic id, a month, quarter or basis review, or a visitor's public V- id.
    # Section 18: fictional suppliers' invoices, payment runs and bank detail requests. Section 19: capital checks,
        # treaty changes and reinsurance reviews.
    ok = re.compile(r"^(P-)?(C\d{6}|V-[0-9a-f]{16})$|^(M\d{4}-\d{2}|Q\d{4}-\d|BASIS-\d{4}-\d{2}|CAPITAL-\d{4}-\d{2}|TREATY-\d{4}-\d{2}|REINSURANCE-\d{4})$"
                    r"|^((INV\d{2}-\d{5}(-C)?|QX-\d{4})#\d+|RUN-\d{4}-\d{2}-\d{2}|BCR-\d{6}-\d{3})$")
    cases = {r["case"] for ag in agent_activity(entries)["agents"].values() for r in ag["recent"] + ag["recent_sign_offs"]}
    assert cases and all(ok.match(c) for c in cases), sorted(c for c in cases if not ok.match(c))


def test_long_text_and_lists_are_trimmed():
    entries = [{"seq": 0, "event": "market.update", "case_id": "M2027-01", "actor": "world", "payload": {}},
               {"seq": 1, "event": "agent.decision", "case_id": "X", "actor": "finance", "version": "1",
                "payload": {"owner": "SMF2", "reasons": ["R"], "output": {"t": "x" * 1000, "l": list(range(50))}}}]
    out = agent_activity(entries)["agents"]["finance"]["recent"][0]["output"]
    assert len(out["t"]) == 401 and len(out["l"]) == 21 and out["l"][-1] == "… and 30 more"
