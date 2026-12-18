"""The website's customer service rules must classify every message as the engine's agent does.

Uses the scripted messages in tests/fixtures/scripted_messages.json (changes, questions,
cancellations, bereavements, complaints, signs of vulnerability and attempts to
manipulate the AI) plus 2,000 messages stitched together from their phrases.
"""

import json
import random
import subprocess
from pathlib import Path

from insurer.agents.customer_service import CustomerServiceAgent
from insurer.limits import LIMITS

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "tests" / "fixtures" / "scripted_messages.json").read_text())


def gate(out):
    if out["vulnerable"]:
        return "vulnerable_customer"
    if out["intent"] == "complaint" and not out["uphold"]:
        return "complaint_rejection"
    return None


def engine(c):
    out = CustomerServiceAgent().rules(c["message"], c.get("facts", {}))
    return {**out, "gate": gate(out)}


def website(cases):
    out = subprocess.run(["node", str(ROOT / "tests" / "customer_service_cli.js")], input=json.dumps(cases),
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def test_scripted_messages_cover_every_kind_of_contact():
    kinds = {c["id"].split("-")[0] for c in CASES}
    assert kinds == {"svc", "q", "cx", "bv", "cp", "vu", "mx"}
    intents = {engine(c)["intent"] for c in CASES}
    assert intents == {"servicing", "question", "cancellation", "bereavement", "complaint"}
    assert {engine(c)["gate"] for c in CASES} == {None, "vulnerable_customer", "complaint_rejection"}


def test_scripted_messages_match_engine():
    web = website(CASES)
    assert web["version"] == CustomerServiceAgent.version
    assert web["deadline"] == LIMITS.complaint_deadline_days
    for c, w in zip(CASES, web["results"]):
        assert w == engine(c), c["id"]


def test_stitched_messages_match_engine():
    rng = random.Random(5)
    words = [w for c in CASES for w in c["message"].split()]
    facts = [{}, {"duplicate_collection": True}, {"days_to_first_response": 9}, {"claim_days_open": 40}]
    cases = [{"message": " ".join(rng.choice(words) for _ in range(rng.randint(3, 25))), "facts": rng.choice(facts)}
             for _ in range(2000)]
    for c, w in zip(cases, website(cases)["results"]):
        assert w == engine(c), c
