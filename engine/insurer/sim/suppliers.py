"""The simulated suppliers (build plan section 18): who the company buys from, and the invoices they send.

Every supplier is fictional and every figure illustrative. Their contracts split the company's published expense
formula (insurer/agents/finance.py EXPENSES) between them, so the formula stays the size of the yearly budget:

    running costs     £20,000 a month: hosting and software £7,500, offices £6,000, professional services £6,500
    administration    £4.00 per policy per month: policy system £2.60, printing and post £0.90, Bacs bureau £0.50
    acquisition       £150 per new policy: marketing £120, medical evidence and identity checks £30

Like the simulated bank, the suppliers' world also plants the problems a real accounts payable team meets, and keeps
a hidden list the company never reads:

    duplicate         the same invoice sent again (same number, or a new number for the same work)
    over_contract     an invoice for more than the contract allows; once disputed, a corrected one follows
    uncontracted      an invoice from a business the company has no contract with
    bank_change       an email asking to pay a supplier's invoices to new bank details. Most are fraud (mandate
                      fraud); a few are genuine. Only calling the supplier back on the number already on file tells
                      them apart.

The rates are illustrative assumptions, not measured.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

# id: (name, category, basis, rate). basis: month (fixed a month), policy (per policy in force), new (per new policy)
SUPPLIERS: dict[str, tuple[str, str, str, float]] = {
    "SUP-01": ("Fernhill Cloud Services (fictional)", "running", "month", 7_500.0),
    "SUP-02": ("Osier House Lettings (fictional)", "running", "month", 6_000.0),
    "SUP-03": ("Kestrel Professional Services (fictional)", "running", "month", 6_500.0),
    "SUP-04": ("Tamar Policy Systems (fictional)", "administration", "policy", 2.60),
    "SUP-05": ("Wyvern Print and Post (fictional)", "administration", "policy", 0.90),
    "SUP-06": ("Bacsline Bureau (fictional)", "administration", "policy", 0.50),
    "SUP-07": ("Harbour Lane Marketing (fictional)", "acquisition", "new", 120.0),
    "SUP-08": ("Clearview Medical Evidence (fictional)", "acquisition", "new", 30.0),
}
WHAT = {"SUP-01": "Hosting and software", "SUP-02": "Office rent and service charge", "SUP-03": "Compliance, legal and actuarial support",
        "SUP-04": "Policy administration system", "SUP-05": "Letters printed and posted", "SUP-06": "Direct Debit bureau",
        "SUP-07": "Marketing for new policies", "SUP-08": "Medical evidence and identity checks"}
UNCONTRACTED = [("Quayside Consulting (fictional)", "Advice we did not ask for"),
                ("Northlight Office Supplies (fictional)", "Stationery order"),
                ("Brackenridge Events (fictional)", "Conference stand")]
TERMS_DAYS = 30

# monthly chance of each planted problem (illustrative)
RATES = {"duplicate": 0.15, "over_contract": 0.10, "uncontracted": 0.08, "fraud_bank_change": 0.12,
         "genuine_bank_change": 0.02}


def first_working_day(d: date) -> date:
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def last_day(today: str) -> date:
    d = date.fromisoformat(today)
    return date(d.year + (d.month == 12), d.month % 12 + 1, 1) - timedelta(days=1)


def bank_details(sid: str, n: int) -> str:
    """Fictional bank details: a demo sort code and an account number that only identifies the version."""
    return f"00-00-00 / {int(sid[-2:]) * 1000 + n:08d}"


@dataclass
class SupplierWorld:
    seed: int = 1
    rng: random.Random = field(init=False)
    truth: list[dict[str, Any]] = field(default_factory=list)  # the hidden list: never read by the company
    requests: dict[str, dict[str, Any]] = field(default_factory=dict)  # bank change requests, with whether genuine
    _reissue: list[dict[str, Any]] = field(default_factory=list)
    _n: int = 0

    def __post_init__(self):
        self.rng = random.Random(self.seed * 7919 + 41)

    def contract_file(self) -> dict[str, dict[str, Any]]:
        """What the company holds when it signs each contract: the rate, and the bank details and phone number."""
        return {sid: {"supplier_id": sid, "name": n, "category": c, "basis": b, "rate": r, "what": WHAT[sid],
                      "bank_details": bank_details(sid, 1), "phone_on_file": f"0000 000 0{int(sid[-2:]):02d}",
                      "terms_days": TERMS_DAYS}
                for sid, (n, c, b, r) in SUPPLIERS.items()}

    def _number(self, sid: str) -> str:
        self._n += 1
        return f"{sid.replace('SUP-', 'INV')}-{self._n:05d}"

    def invoices(self, today: str, in_force: int, new_policies: int) -> list[dict[str, Any]]:
        """This month's invoices: the contracted work, any corrected invoices owed, and the planted problems."""
        month = today[:7]
        start, end = first_working_day(date.fromisoformat(today)), last_day(today)
        out = []
        for sid, (name, cat, basis, rate) in SUPPLIERS.items():
            qty = 1 if basis == "month" else in_force if basis == "policy" else new_policies
            amount = round(rate * qty, 2)
            if not amount:
                continue
            on = start if basis == "month" else end  # fixed fees in advance; per-policy work at month end
            out.append({"number": self._number(sid), "supplier_id": sid, "supplier": name, "date": on.isoformat(),
                        "period": month, "quantity": qty, "amount": amount, "what": WHAT[sid]})
        out += [dict(x, date=start.isoformat()) for x in self._reissue]
        self._reissue = []
        r = self.rng
        roll = {k: r.random() for k in ("duplicate", "over_contract", "uncontracted")}
        normal = [i for i in out if not i.get("corrects")]
        if normal and roll["over_contract"] < RATES["over_contract"]:
            i = r.choice(normal)
            i["amount"] = round(i["amount"] * (1 + r.choice((0.08, 0.12, 0.2))), 2)
            self.truth.append({"kind": "over_contract", "month": month, "number": i["number"], "supplier_id": i["supplier_id"]})
        if normal and roll["duplicate"] < RATES["duplicate"]:
            i = r.choice(normal)
            same_number = r.random() < 0.5
            dup = dict(i, number=i["number"] if same_number else self._number(i["supplier_id"]),
                       date=(date.fromisoformat(i["date"]) + timedelta(days=r.randint(0, 3))).isoformat())
            if dup["date"] > end.isoformat():
                dup["date"] = end.isoformat()
            out.append(dup)
            self.truth.append({"kind": "duplicate", "month": month, "number": dup["number"], "supplier_id": i["supplier_id"],
                               "same_number": same_number})
        if roll["uncontracted"] < RATES["uncontracted"]:
            name, what = r.choice(UNCONTRACTED)
            n = f"QX-{self.rng.randint(1000, 9999)}"
            out.append({"number": n, "supplier_id": None, "supplier": name, "date": (start + timedelta(days=r.randint(2, 20))).isoformat(),
                        "period": month, "quantity": 1, "amount": round(r.uniform(800, 9_000), 2), "what": what})
            self.truth.append({"kind": "uncontracted", "month": month, "number": n, "supplier_id": None})
        return sorted(out, key=lambda i: (i["date"], i["number"]))

    def disputed(self, invoice: dict[str, Any], contract: dict[str, Any]) -> None:
        """An over-contract invoice was disputed: the supplier sends a corrected one at the contract price."""
        if contract is None:
            return
        amount = round(contract["rate"] * invoice["quantity"], 2)
        keep = ("supplier_id", "supplier", "period", "quantity", "what")
        self._reissue.append({**{k: invoice[k] for k in keep}, "number": invoice["number"] + "-C", "amount": amount,
                              "corrects": invoice["number"]})

    def bank_change_requests(self, today: str) -> list[dict[str, Any]]:
        out = []
        r = self.rng
        for kind in ("fraud_bank_change", "genuine_bank_change"):
            if r.random() < RATES[kind]:
                sid = r.choice(sorted(SUPPLIERS))
                rid = f"BCR-{today[:7].replace('-', '')}-{len(self.requests) + 1:03d}"
                genuine = kind == "genuine_bank_change"
                req = {"request_id": rid, "supplier_id": sid, "received": (date.fromisoformat(today) + timedelta(days=r.randint(3, 20))).isoformat(),
                       "new_details": f"00-00-00 / {r.randint(10**7, 10**8 - 1):08d}",
                       "channel": "email", "says": "We have changed banks. Please pay all future invoices to the account below."}
                self.requests[rid] = {**req, "genuine": genuine}
                if not genuine:
                    self.truth.append({"kind": "bank_change", "month": today[:7], "request_id": rid, "supplier_id": sid})
                out.append(req)
        return out

    def call_back(self, request_id: str) -> bool:
        """A person calls the supplier on the number on file: the real supplier confirms only a genuine change."""
        return bool(self.requests.get(request_id, {}).get("genuine"))
