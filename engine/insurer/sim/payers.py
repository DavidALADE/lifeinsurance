"""How simulated customers respond when a premium is missed (build plan section 14). Clearly a simulation.

The bank (sim/bank.py) decides who can't pay and why. This module decides what those customers do next: whether
they reply to the letters, what they say, which support they ask for, and whether they restart a lapsed policy.
It has its own random stream, so it never changes who the simulated world makes apply, write in or die, or what
the bank does.

Every rate here is ILLUSTRATIVE, stated in docs/credit-control.md. The published figures it is checked against:
FCA Financial Lives 2024 (11% of adults missed a bill or credit payment in 6 months) drives the bank; the shares
below only shape the conversation that follows.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

REPLY_RATE = 0.55  # replies to one of the three letters, or gets in touch
DISCLOSES_DIFFICULTY = 0.6  # of repliers who missed with reason 0: says why
CODE1 = (("cancel", 0.5), ("new_mandate", 0.3))  # instruction cancelled: meant to cancel / new Direct Debit / silent
CODEB_NEW_DETAILS = 0.6  # account closed: gives new details
WRITE_OFF_ASK = 0.05  # asks for the arrears to be written off
REINSTATE_MONTHLY = 0.04  # a lapsed customer restarts their cover, each month within 6 months
DECLARES_NO_CHANGE = 0.9  # a 3-6 month restart: health unchanged
LONG_HOLIDAY_ASK = 0.05  # asks for a holiday longer than 3 months

DIFFICULTY = [  # (sign, message, what they ask for)
    ("financial", "I lost my job last month and I can't afford it right now. Can I take a break from paying?", "payment_holiday"),
    ("financial", "Money is tight until payday, can you change the date to later in the month?", "move_date"),
    ("financial", "I'm on universal credit now and can't afford the premium. Can I lower my cover?", "reduce_cover"),
    ("health", "I've been in hospital and I'm off sick, so money is tight. Can I pause payments for a while?", "payment_holiday"),
    ("bereavement", "My mum passed away and I'm behind on everything. Can I have a payment holiday?", "payment_holiday"),
]
NO_DIFFICULTY = [
    ("Sorry, I forgot to move money across. Can you change the date to payday, the 25th?", "move_date"),
    ("Sorry, we missed it. Please take it again next month, I'll pay what I owe then.", "move_date"),
    ("I've switched bank, I'll put the new details in My account.", "new_mandate"),
]
WRITE_OFF = "Can you just write off what I owe? I'll keep paying after that."
CANCEL = "I meant to cancel, I don't want the policy any more."
NEW_DETAILS = "My old account closed. I've switched bank and added my new details in My account."


@dataclass
class Reply:
    day: int
    message: str
    wants: str  # the truth, for validation: what the customer was asking for
    sign: str | None  # the truth: the difficulty the customer described, if any
    then: str | None = None  # after a write-off request is refused, the support they take


class PayerBehaviour:
    def __init__(self, seed: int = 1):
        self.rng = random.Random(seed * 7919 + 29)

    def reply(self, code: str | None) -> Reply | None:
        r = self.rng
        day = r.randint(2, 28)
        if code == "1":
            x, acc = r.random(), 0.0
            for wants, share in CODE1:
                acc += share
                if x < acc:
                    return Reply(day, CANCEL if wants == "cancel" else NEW_DETAILS.replace("My old account closed. ", ""),
                                 wants, None)
            return None
        if code in ("B", None):
            return Reply(day, NEW_DETAILS, "new_mandate", None) if r.random() < CODEB_NEW_DETAILS else None
        if r.random() >= REPLY_RATE:
            return None
        if r.random() < WRITE_OFF_ASK:
            return Reply(day, WRITE_OFF, "write_off", None, then="payment_holiday")
        if r.random() < DISCLOSES_DIFFICULTY:
            sign, msg, wants = r.choice(DIFFICULTY)
            return Reply(day, msg, wants, sign)
        msg, wants = r.choice(NO_DIFFICULTY)
        return Reply(day, msg, wants, None)

    def holiday_months(self) -> int:
        return self.rng.randint(4, 6) if self.rng.random() < LONG_HOLIDAY_ASK else self.rng.randint(1, 3)

    def reinstates(self) -> bool:
        return self.rng.random() < REINSTATE_MONTHLY

    def declaration(self) -> str:
        return "no_change" if self.rng.random() < DECLARES_NO_CHANGE else "change"
