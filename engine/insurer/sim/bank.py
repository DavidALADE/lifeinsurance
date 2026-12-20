"""The simulated bank (build plan section 13). Clearly a simulation: no real bank, account or payment is involved.

The company sends it a Direct Debit file each month. It answers the way a UK bank does through Bacs:

* the whole file is credited to Larkfield's account on the collection date;
* each Direct Debit the customer's bank could not pay comes back as an unpaid item, debited from the account, with
  the reason code the Bacs report (ARUDD) uses;
* other money arrives or leaves the way it does in real life: a customer pays arrears by bank transfer and forgets
  the reference, a customer pays twice, money arrives from someone who isn't a customer, a customer's bank reclaims a premium under the Direct Debit Guarantee, and
  the bank takes its monthly charges.

Those last items are the "planted problems" the company must find. The bank keeps a hidden list of them
(`self.truth`) that the company never sees; validation compares it with what the company found.

Who fails to pay, and why. FCA Financial Lives, cost of living recontact survey (January 2024): 11% of UK adults had
fallen behind on, or missed, a domestic bill or credit payment in the previous 6 months. People prioritise some
bills: 26% of renters missed a bill but only 7.2% missed rent; 5% of mortgage holders missed a bill but only 1.7% a
mortgage payment. So a prioritised payment is missed by about 0.3 of the people who miss any bill (7.2/26 = 0.28,
1.7/5 = 0.34). We treat a life premium the same way. The survey also finds people in the most deprived areas are
2.8 times as likely as those in the least deprived not to be coping (48% against 17%); we assume missing bills
follows the same gradient across deprivation, with the England average held at 11% (ASSUMPTION, stated in
docs/collections.md). A customer in difficulty usually misses more than one month, so difficulty comes in episodes:
an episode starts with the monthly chance below and lasts on average three months, during which each collection
fails four times in five (ILLUSTRATIVE).

Reason codes. Industry guidance says "refer to payer" and "instruction cancelled" make up 90-95% of unpaid Direct
Debits. We use 65% refer to payer, 30% instruction cancelled and 5% account closed (ILLUSTRATIVE shares within that).
After an instruction is cancelled or the account closed, nothing more can be collected until a new mandate exists.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any, Callable

# Bacs ARUDD reason codes used here (published scheme codes; see docs/collections.md for the source).
REASON_CODES = {"0": "Refer to payer", "1": "Instruction cancelled", "2": "Payer deceased", "B": "Account closed"}
CODE_SHARES = (("0", 0.65), ("1", 0.30), ("B", 0.05))

MISSED_ANY_BILL_6M = 0.11  # FCA Financial Lives, Jan 2024
PRIORITY_SHARE = 0.30  # share of bill-missers who miss a prioritised payment (rent 0.28, mortgage 0.34)
DEPRIVATION_RATIO = 48 / 17  # most vs least deprived not coping, applied to missing bills (assumption)
EPISODE_MEAN_MONTHS = 3  # ILLUSTRATIVE
FAIL_IN_EPISODE = 0.8  # ILLUSTRATIVE
REPRESENT_PAYS = 0.35  # a re-presented Direct Debit is paid (ILLUSTRATIVE; section 14)

# Planted problems, per policy in force per month (ILLUSTRATIVE rates, chosen so a month of ~1,000 policies has a
# handful). An arrears payment by transfer is a share of the policies in arrears.
DUPLICATE_RATE = 0.002
GUARANTEE_CLAIM_RATE = 0.001
ARREARS_TRANSFER_SHARE = 0.25
ARREARS_NO_REFERENCE_SHARE = 0.5  # of those transfers, the share that forget the reference
UNKNOWN_SENDER_RATE = 0.001  # money from someone who isn't a customer, matching nothing
CHARGE_PER_ITEM = 0.20  # bank charges, £ per Direct Debit item, plus a fixed monthly fee (ILLUSTRATIVE)
CHARGE_FIXED = 25.0


def six_month_miss_rate(imd_decile: int | None) -> float:
    """Share of people who miss a bill in six months, by deprivation decile (1 = most deprived), averaging 11%."""
    if imd_decile is None:
        return MISSED_ANY_BILL_6M
    least = 2 * MISSED_ANY_BILL_6M / (1 + DEPRIVATION_RATIO)
    most = least * DEPRIVATION_RATIO
    return most + (least - most) * (imd_decile - 1) / 9


def monthly_onset(imd_decile: int | None) -> float:
    """Monthly chance that a difficulty episode starts which hits this premium."""
    q = PRIORITY_SHARE * six_month_miss_rate(imd_decile)
    return 1 - (1 - q) ** (1 / 6)


def reference(policy_id: str, month: str) -> str:
    """The reference on every Direct Debit and on customers' bank statements."""
    return f"LKF{policy_id}-{month.replace('-', '')}"


@dataclass
class SimulatedBank:
    seed: int = 1
    balance: float = 0.0
    statement: list[dict[str, Any]] = field(default_factory=list)
    truth: list[dict[str, Any]] = field(default_factory=list)  # hidden from the company
    episodes: dict[str, int] = field(default_factory=dict)  # policy -> months of difficulty left
    mandates: dict[str, str] = field(default_factory=dict)  # policy -> "active" | "cancelled" | "closed"

    def __post_init__(self):
        # Its own random stream, so the bank never changes who the simulated world makes apply, write in or die.
        self.rng = random.Random(self.seed * 7919 + 13)

    def _line(self, date: str, kind: str, amount: float, ref: str, **extra) -> dict[str, Any]:
        self.balance = round(self.balance + amount, 2)
        line = {"line": len(self.statement) + 1, "date": date, "type": kind, "amount": round(amount, 2),
                "reference": ref, **extra}
        self.statement.append(line)
        return line

    def lines_since(self, n: int) -> list[dict[str, Any]]:
        return self.statement[n:]

    # ---- Direct Debits ------------------------------------------------------------------------------------------
    def collect(self, items: list[dict[str, Any]], profile: Callable[[str], dict[str, Any] | None],
                date: str) -> list[dict[str, Any]]:
        """items: [{policy_id, reference, amount}]. profile(policy_id) gives the payer's imd_decile, or None for a
        visitor's policy (its payments come from the website, so the bank always pays it here)."""
        if not items:
            return []
        self._line(date, "dd_credit", sum(i["amount"] for i in items), f"BACS-{date[:7]}", items=len(items))
        results = []
        for it in items:
            pid, prof = it["policy_id"], profile(it["policy_id"])
            code = None
            if prof is not None:
                code = self._payer_result(pid, prof.get("imd_decile"))
            if code:
                self._line(date, "dd_unpaid", -it["amount"], it["reference"], code=code)
            results.append({**it, "paid": code is None, "code": code,
                            "reason": REASON_CODES.get(code) if code else None})
        return results

    def _payer_result(self, pid: str, imd: int | None) -> str | None:
        state = self.mandates.get(pid, "active")
        if state == "cancelled":
            return "1"
        if state == "closed":
            return "B"
        left = self.episodes.get(pid, 0)
        if left == 0 and self.rng.random() < monthly_onset(imd):
            left = 1 + int(self.rng.expovariate(1 / (EPISODE_MEAN_MONTHS - 1)))
        if left == 0:
            return None
        self.episodes[pid] = left - 1
        if self.rng.random() >= FAIL_IN_EPISODE:
            return None
        r, acc = self.rng.random(), 0.0
        for code, share in CODE_SHARES:
            acc += share
            if r < acc:
                break
        if code == "1":
            self.mandates[pid] = "cancelled"
        elif code == "B":
            self.mandates[pid] = "closed"
        return code

    def new_mandate(self, pid: str) -> None:
        self.mandates[pid] = "active"

    def skip(self, pid: str) -> None:
        """No collection this month (a payment holiday, section 14): a difficulty episode still runs its course."""
        if self.episodes.get(pid, 0) > 0:
            self.episodes[pid] -= 1

    def represent(self, item: dict[str, Any], date: str) -> bool:
        """Section 14: a Direct Debit returned with reason 0 is collected once more. The customer's bank pays it
        with the chance below (ILLUSTRATIVE); otherwise it comes back unpaid again with reason 0."""
        self._line(date, "dd_credit", item["amount"], item["reference"], represented=True)
        if self.rng.random() < REPRESENT_PAYS:
            return True
        self._line(date, "dd_unpaid", -item["amount"], item["reference"], code="0", represented=True)
        return False

    # ---- everything else that moves money ------------------------------------------------------------------------
    def pay_out(self, date: str, amount: float, ref: str, kind: str = "payment_out") -> None:
        """A payment the company instructed (claims, refunds, expenses, reinsurance). Executed as instructed."""
        if amount:
            self._line(date, kind, -abs(amount), ref)

    def receive(self, date: str, amount: float, ref: str, kind: str = "receipt") -> None:
        """Money the company expected and arranged itself (reinsurance recoveries and commission)."""
        if amount:
            self._line(date, kind, abs(amount), ref)

    def month_end_items(self, date: str, month: str, policies: list[dict[str, Any]], collected: list[dict[str, Any]],
                        n_items: int) -> None:
        """Customers' own transfers, Direct Debit Guarantee claims and bank charges: the planted problems.
        policies: in-force policies with {policy_id, premium, arrears_gbp, visitor}."""
        for p in policies:
            if p.get("visitor"):
                continue
            if p["arrears_gbp"] > 0 and self.rng.random() < ARREARS_TRANSFER_SHARE:
                no_ref = self.rng.random() < ARREARS_NO_REFERENCE_SHARE
                ref = "" if no_ref else reference(p["policy_id"], month)
                ln = self._line(date, "direct_credit", p["arrears_gbp"], ref, payer="customer transfer")
                self.truth.append({"line": ln["line"], "kind": "arrears_no_reference" if no_ref else "arrears_transfer",
                                   "policy_id": p["policy_id"], "amount": p["arrears_gbp"],
                                   "expected": "allocate to the policy's arrears"})
                self.new_mandate(p["policy_id"])  # paying up comes with a new instruction
            elif p["arrears_gbp"] == 0 and self.rng.random() < DUPLICATE_RATE:
                ln = self._line(date, "direct_credit", p["premium"], reference(p["policy_id"], month),
                                payer="customer transfer")
                self.truth.append({"line": ln["line"], "kind": "duplicate_payment", "policy_id": p["policy_id"],
                                   "amount": p["premium"], "expected": "refund the customer"})
        for c in collected:
            if c["paid"] and not c.get("visitor") and self.rng.random() < GUARANTEE_CLAIM_RATE:
                ln = self._line(date, "dd_indemnity", -c["amount"], c["reference"], code="DDIC")
                self.truth.append({"line": ln["line"], "kind": "guarantee_claim", "policy_id": c["policy_id"],
                                   "amount": c["amount"], "expected": "reverse the premium; arrears; tell credit control"})
        for _ in range(sum(self.rng.random() < UNKNOWN_SENDER_RATE for _ in policies)):
            amt = round(self.rng.uniform(10, 200), 2)
            ln = self._line(date, "direct_credit", amt, "", payer="unknown")
            self.truth.append({"line": ln["line"], "kind": "unknown_sender", "amount": amt,
                               "expected": "suspense; a person decides after 30 days"})
        fee = round(CHARGE_FIXED + CHARGE_PER_ITEM * n_items, 2)
        ln = self._line(date, "bank_charge", -fee, f"CHARGES-{month.replace('-', '')}")
        self.truth.append({"line": ln["line"], "kind": "bank_charge", "amount": fee, "expected": "post as an expense"})
