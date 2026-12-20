"""Collections Agent (build plan section 13): takes the premiums and matches money to policies.

Two jobs, both mostly published rules:

* `run`: the monthly Direct Debit file. Every in-force policy with a live instruction is collected on its due
  date; a policy whose instruction was cancelled or whose account closed can't be collected and goes straight to
  arrears. When a premium changes, the customer is told at least 10 working days before, as the Direct Debit
  Guarantee requires.
* `allocate`: money that arrives other than by Direct Debit (bank transfers). With the policy's reference, the rules
  match it. Without one, the rules match it only when exactly one policy owes exactly that amount. Otherwise an AI
  model may propose a match, but only to a policy that owes exactly that amount, and the proposal is recorded as
  the model's. Anything still unmatched goes to the suspense account.

Money that arrives for a policy that owes nothing (a customer paying twice) is owed back to the customer and is
refunded the same month.
"""

from __future__ import annotations

import json

from .base import Agent, AgentContext

ADVANCE_NOTICE_WORKING_DAYS = 10  # Direct Debit Guarantee

SCHEMA = {"type": "object", "required": ["policy_id", "why"],
          "properties": {"policy_id": {"type": "string"}, "why": {"type": "string"}}}
SYSTEM = ("You match a bank transfer with no reference to a policy of a simulated UK life insurer. You see the "
          "transfer and the policies that owe exactly that amount. Pick the most likely policy, or answer "
          "policy_id \"none\" if you can't tell. Answer only with JSON: {\"policy_id\": \"...\", \"why\": \"...\"}.")


def working_days_before(date: str, n: int) -> str:
    from datetime import date as D, timedelta
    d = D.fromisoformat(date)
    while n:
        d -= timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d.isoformat()


class CollectionsAgent(Agent):
    name = "collections"
    version = "1.1.0"
    owner = "SMF2 Chief Finance Officer"
    model_capable = True

    def run(self, case, ctx: AgentContext):
        task = ctx.inputs["task"]
        return self._run_file(ctx) if task == "run" else self._allocate(ctx)

    def _run_file(self, ctx: AgentContext):
        from ..sim.bank import reference
        inp = ctx.inputs
        items, blocked, notices = [], [], []
        holidays = []
        for p in inp["policies"]:  # [{policy_id, premium, mandate, last_amount, amount?, holiday?}]
            amount = round(p.get("amount", p["premium"]), 2)  # section 14: the premium plus any agreed instalment
            if p.get("holiday"):  # section 14: an agreed payment holiday; cover carries on
                holidays.append(p["policy_id"])
                continue
            if p["mandate"] != "active":
                blocked.append({"policy_id": p["policy_id"], "amount": amount, "why": f"instruction {p['mandate']}"})
                continue
            items.append({"policy_id": p["policy_id"], "amount": amount,
                          "reference": reference(p["policy_id"], inp["month"])})
            if p.get("last_amount") is not None and abs(p["last_amount"] - amount) > 0.005:
                notices.append({"policy_id": p["policy_id"], "new_amount": amount,
                                "send_by": working_days_before(inp["collection_date"], ADVANCE_NOTICE_WORKING_DAYS)})
        out = {"month": inp["month"], "collection_date": inp["collection_date"], "items": items,
               "total_gbp": round(sum(i["amount"] for i in items), 2), "not_collected": blocked,
               "advance_notices": notices, "on_holiday": holidays}
        reasons = [f"FILE_{len(items)}_ITEMS"] + ([f"PAYMENT_HOLIDAY_{len(holidays)}"] if holidays else []) + ([f"NOT_COLLECTED_{len(blocked)}_NO_INSTRUCTION"] if blocked else []) \
            + ([f"ADVANCE_NOTICES_{len(notices)}"] if notices else [])
        return self.result(out, reasons)

    def _allocate(self, ctx: AgentContext):
        inp = ctx.inputs
        owed = {o["policy_id"]: o for o in inp["owed"]}  # [{policy_id, arrears_gbp, references}]
        by_ref = {r: o["policy_id"] for o in inp["owed"] for r in o["references"]}
        by_ref.update({r: pid for pid, refs in inp.get("references", {}).items() for r in refs})
        results, reasons, model_info = [], [], None
        for t in inp["receipts"]:  # [{line, date, amount, reference}]
            pid = by_ref.get(t["reference"]) if t["reference"] else None
            how = "reference"
            if pid is None and not t["reference"]:
                cands = sorted(k for k, o in owed.items() if abs(o["arrears_gbp"] - t["amount"]) < 0.005)
                if len(cands) == 1:
                    pid, how = cands[0], "unique_amount"
                elif len(cands) > 1:
                    prompt = json.dumps({"transfer": t, "policies_owing_that_amount": cands})
                    ans, model_info, r = self.ask_model(ctx, "match_transfer", SYSTEM, prompt, SCHEMA,
                                                        check=lambda a: None if a["policy_id"] in cands + ["none"]
                                                        else "not one of the candidates")
                    reasons += r
                    if ans and ans["policy_id"] != "none":
                        pid, how = ans["policy_id"], "model"
            if pid is None:
                results.append({**t, "action": "suspense", "policy_id": None})
                continue
            arrears = owed.get(pid, {}).get("arrears_gbp", 0.0)
            if arrears >= t["amount"] - 0.005:
                results.append({**t, "action": "clear_arrears", "policy_id": pid, "matched_by": how})
                if pid in owed:
                    owed[pid] = {**owed[pid], "arrears_gbp": round(arrears - t["amount"], 2)}
            else:
                results.append({**t, "action": "refund_overpayment", "policy_id": pid, "matched_by": how,
                                "refund_gbp": round(t["amount"] - arrears, 2)})
        counts = {}
        for r in results:
            counts[r["action"]] = counts.get(r["action"], 0) + 1
        reasons = [f"{k.upper()}_{v}" for k, v in sorted(counts.items())] + reasons or ["NOTHING_TO_ALLOCATE"]
        return self.result({"allocations": results}, reasons, model=model_info)
