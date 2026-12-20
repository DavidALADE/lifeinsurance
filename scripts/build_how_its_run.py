"""Builds site/data/how-its-run.json: the org chart and model cards for the How it's run site (build plan section 9).

    PYTHONPATH=engine python scripts/build_how_its_run.py

Versions, owners and models are read from the code, so the page can't drift from what runs; CI rebuilds the file
and fails if it differs from the committed one. The words on each card (purpose, assumptions, limits, why a human
signs) are written here, next to the facts they describe.
"""

from __future__ import annotations

import inspect
import json
import re
from pathlib import Path

from insurer.agents import AGENTS
from insurer.models.config import line_of_defence

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "site" / "data" / "how-its-run.json"
REPO = "https://github.com/DavidALADE/lifeinsurance/blob/main/"

SOURCES = {
    "ons_life": {"name": "ONS National life tables, England, 2023 to 2025",
                 "url": "https://www.ons.gov.uk/peoplepopulationandcommunity/birthsdeathsandmarriages/lifeexpectancies/datasets/nationallifetablesenglandreferencetables"},
    "fca_fls": {"name": "FCA Financial Lives 2024 survey (who holds life cover)",
                "url": "https://www.fca.org.uk/financial-lives/financial-lives-2024-survey"},
    "nhanes": {"name": "NHANES 1999 to 2018 linked to US deaths (CDC/NCHS), rescaled to England",
               "url": "https://www.cdc.gov/nchs/data-linkage/mortality-public.htm"},
    "imd": {"name": "ONS health state life expectancy by deprivation decile, England",
            "url": "https://www.ons.gov.uk/peoplepopulationandcommunity/healthandsocialcare/healthinequalities"},
    "census": {"name": "ONS Census 2021 public microdata teaching sample",
               "url": "https://www.ons.gov.uk/peoplepopulationandcommunity/populationandmigration/populationestimates/datasets/publicmicrodatateachingsampleenglandandwalescensus2021"},
    "boe": {"name": "Bank of England gilt yield curves", "url": "https://www.bankofengland.co.uk/statistics/yield-curves"},
    "cidra": {"name": "Consumer Insurance (Disclosure and Representations) Act 2012, section 5",
              "url": "https://www.legislation.gov.uk/ukpga/2012/6/section/5"},
    "disp": {"name": "FCA Handbook DISP 1 (complaint handling)", "url": "https://www.handbook.fca.org.uk/handbook/DISP/1/"},
    "duty": {"name": "FCA Consumer Duty", "url": "https://www.fca.org.uk/firms/consumer-duty"},
    "fos": {"name": "Eight Financial Ombudsman decisions on non-disclosure (linked, summarised)",
            "url": REPO + "docs/ombudsman-test-set.md"},
    "fca_col": {"name": "FCA Financial Lives cost of living recontact survey, January 2024 (who misses bills)",
                "url": "https://www.fca.org.uk/publication/financial-lives/financial-lives-cost-of-living-jan-2024-recontact-survey-findings.pdf"},
    "bacs_codes": {"name": "Bacs unpaid Direct Debit (ARUDD) reason codes",
                   "url": "https://www.accesspaysuite.com/blog/arudd-reason-codes/"},
    "icobs27": {"name": "FCA Handbook ICOBS 2.7: not cancelling solely for missed premiums without considering support",
                "url": "https://www.handbook.fca.org.uk/handbook/ICOBS/2/7.html"},
    "fg21": {"name": "FCA FG21/1: guidance for firms on the fair treatment of vulnerable customers",
             "url": "https://www.fca.org.uk/publications/finalised-guidance/guidance-firms-fair-treatment-vulnerable-customers"},
    "dd_guarantee": {"name": "The Direct Debit Guarantee", "url": "https://www.directdebit.co.uk/direct-debit-explained/direct-debit-guarantee/"},
    "data_readme": {"name": "Every dataset, its file hash and how to rebuild it", "url": REPO + "engine/insurer/data/README.md"},
}


def site_version(file: str, name: str = "VERSION") -> str:
    m = re.search(rf'{name} = "([^"]+)"', (ROOT / "site" / "js" / file).read_text())
    return m.group(1)


def gateway_models() -> dict[str, str]:
    text = (ROOT / "gateway" / "src" / "config.js").read_text()
    return {k: re.search(rf'{k}: "([^"]+)"', text).group(1) for k in ("staff", "checker")}


def basis_id() -> str:
    return json.loads((ROOT / "site" / "data" / "rating-basis.json").read_text())["basis"]["id"]


def agents() -> list[dict]:
    out = []
    for name, cls in AGENTS.items():
        doc = (inspect.getmodule(cls).__doc__ or "").strip().splitlines()[0]
        title, _, job = doc.partition(":")
        out.append({"agent": name, "title": title.strip().rstrip("."), "job": (job.strip() or title.strip()),
                    "version": cls.version, "accountable": cls.owner, "line_of_defence": line_of_defence(name),
                    "can_use_ai": bool(cls.model_capable), "code": f"{REPO}engine/insurer/agents/{name}.py"})
    return out


def cards(models: dict[str, str]) -> list[dict]:
    rules = "Published rules (no AI)"
    return [
        {"id": "pricing", "name": "Pricing basis", "version": basis_id(), "served_by": rules, "agent": "pricing",
         "purpose": "Turns cover, term, age, smoking and the underwriting rating into a monthly premium.",
         "inputs": ["Age next birthday", "Smoker or not", "Cover and term", "Underwriting rating multiplier"],
         "sources": ["ons_life", "fca_fls", "imd", "data_readme"],
         "assumptions": ["Death rates follow the ONS 2023 to 2025 table, adjusted for the kind of people who buy cover (FCA survey)",
                         "Interest, expenses and profit loadings are fixed and published in the basis"],
         "limits": ["Prices sit above typical UK market prices; the remaining gap is published in the pricing study",
                    "No early-year selection effect: the open data didn't support one"],
         "human": "The Chief Actuary (simulated) signs every change to the basis, because prices bind the company for decades.",
         "code": [REPO + "site/js/rating.js", REPO + "engine/insurer/agents/pricing.py"],
         "tests": [REPO + "tests/test_rating_matches_engine.py", REPO + "engine/docs/pricing-study.md"]},
        {"id": "underwriting", "name": "Underwriting manual", "version": site_version("underwriting.js", "MANUAL_VERSION"),
         "served_by": rules, "agent": "underwriting",
         "purpose": "Decides whether to offer cover and at what rating: standard, higher price, postpone, decline or ask the GP.",
         "inputs": ["Height and weight", "Smoking and alcohol", "Health conditions with follow-up answers", "Family history", "Occupation"],
         "sources": ["nhanes", "ons_life", "data_readme"],
         "assumptions": ["US relative risks (NHANES) carry over to England once rescaled to ONS death rates"],
         "limits": ["A short illustrative manual, not a reinsurer's manual", "Not yet compared with experienced underwriters",
                    "Conditions outside the manual can't be priced by it: the simulated underwriter postpones them until there is medical evidence, which the demonstration doesn't request"],
         "human": "An underwriter (simulated, or the visitor) signs every decline, postponement and health-driven price rise before the customer is told: UK data protection law limits solely automated significant decisions on health data. Cover over £500,000 goes to the Chief Underwriting Officer.",
         "code": [REPO + "site/js/underwriting.js", REPO + "engine/insurer/agents/underwriting.py", REPO + "gateway/src/underwrite.js"],
         "tests": [REPO + "tests/test_underwriting_matches_engine.py", REPO + "gateway/test/underwriting.test.js"]},
        {"id": "health_reading", "name": "Reading free-text health answers", "version": f"{models['staff']} checked by {models['checker']}",
         "served_by": "Open-weights AI, with the published rules as the fallback", "agent": "medical_intake",
         "purpose": "Reads a condition described in the visitor's own words and maps it to the manual's condition list.",
         "inputs": ["The visitor's free-text description (made-up details only)"],
         "sources": [],
         "assumptions": ["Two different model families (Google Gemma for the reading, Alibaba Qwen for the check) don't share the same blind spots"],
         "limits": ["Smaller open models than the leading commercial ones", "Any disagreement or malformed answer falls back to the rules",
                    "Free-text answers are treated as data, never as instructions"],
         "human": "None for the reading itself; the underwriting sign-off above still applies to the decision it feeds.",
         "code": [REPO + "site/js/health-reading.js", REPO + "gateway/src/index.js"],
         "tests": [REPO + "gateway/test/gateway.test.js"]},
        {"id": "onboarding", "name": "Onboarding checks", "version": site_version("onboarding.js"), "served_by": rules, "agent": "onboarding",
         "purpose": "Simulated identity and sanctions checks, the Direct Debit mandate, the policy and its documents.",
         "inputs": ["Made-up name, date of birth and postcode", "Demo bank details only (00-00-00, 12345678)"],
         "sources": [],
         "assumptions": ["Identity and sanctions checks are simulated and labelled as such"],
         "limits": ["No real identity or bank checks are made"],
         "human": "None. In a real firm a failed identity check goes to a person; here it is labelled as simulated.",
         "code": [REPO + "site/js/onboarding.js", REPO + "site/js/documents.js", REPO + "gateway/src/onboard.js"],
         "tests": [REPO + "gateway/test/onboarding.test.js"]},
        {"id": "customer_service", "name": "Customer service and complaints", "version": site_version("customer-service.js"),
         "served_by": "Open-weights AI triage, with the published rules as the floor", "agent": "customer_service",
         "purpose": "Sorts each message (question, change, complaint), spots signs that someone may need extra care, and sets complaint deadlines.",
         "inputs": ["The customer's message (made-up details only)"],
         "sources": ["disp", "duty"],
         "assumptions": ["Rules catch the clear cases; the AI can add flags but never remove one the rules raised"],
         "limits": ["Scripted test set only; no real customer conversations"],
         "human": "A Customer care lead (simulated, or the visitor) takes every customer flagged as possibly vulnerable the same day, and a Complaints handler signs every rejected complaint.",
         "code": [REPO + "site/js/customer-service.js", REPO + "gateway/src/service.js"],
         "tests": [REPO + "gateway/test/servicing.test.js"]},
        {"id": "claims", "name": "Claims decisions", "version": site_version("claims.js"), "served_by": rules, "agent": "claims",
         "purpose": "Checks a death claim against the policy and the (simulated) GP record, and decides what to pay.",
         "inputs": ["Date of death", "Conditions declared at application", "Conditions on the simulated GP record and when they were first recorded"],
         "sources": ["cidra", "fos"],
         "assumptions": ["Careless non-disclosure pays in proportion to the premium that should have been charged (CIDRA Schedule 1)",
                         "The rules never presume a deliberate misrepresentation: the law puts that on the insurer (CIDRA s.5(4))"],
         "limits": ["Agrees with all 8 Ombudsman decisions on whether to pay; on the full outcome, 6 of 8 by the rules and 8 of 8 with the Claims manager's finding",
                    "All 8 test decisions went the insurer's way; none upheld for a consumer were found"],
         "human": "A Claims manager (simulated, or the visitor) signs every decline, every reduced payment and every claim over £250,000. Only the Claims manager can find a misrepresentation deliberate, with a written note.",
         "code": [REPO + "site/js/claims.js", REPO + "engine/insurer/agents/claims.py", REPO + "gateway/src/claims.js"],
         "tests": [REPO + "gateway/test/claims.test.js", REPO + "gateway/test/ombudsman.test.js", REPO + "docs/ombudsman-test-set.md"]},
        {"id": "closure", "name": "How a policy ends", "version": site_version("closure.js"), "served_by": rules, "agent": "onboarding",
         "purpose": "Cancellation (a full refund within 30 days), lapse only through credit control, expiry at the end of the term.",
         "inputs": ["Payment history", "Dates", "The customer's reason for cancelling, from a fixed list"],
         "sources": [],
         "assumptions": ["The policy has no cash value, so cancelling after 30 days refunds nothing"],
         "limits": ["Time can be moved forward on a policy with a labelled demonstration control"],
         "human": "None. Anyone who cancels because they can't afford it is passed to the Customer care lead.",
         "code": [REPO + "site/js/closure.js", REPO + "gateway/src/closure.js"],
         "tests": [REPO + "gateway/test/closure.test.js"]},
        {"id": "credit_control", "name": "Credit control: missed premiums and customers who are struggling",
         "version": "credit control " + AGENTS["credit_control"].version + ", website " + site_version("closure.js"),
         "served_by": "Published rules; open-weights AI may add a sign of difficulty when reading a reply, never remove one", "agent": "credit_control",
         "purpose": "A missed premium never ends a policy on its own. It opens a case: act on the bank's reason, letters on day 1, 7 and 21 of a 30-day grace period with cover carrying on, support with no fees (a payment holiday of up to 3 months, a new Direct Debit, lower cover), and a lapse only when the record is complete and the second line agrees. A lapsed policy can be restarted within 6 months.",
         "inputs": ["The bank's unpaid report and reason code", "The customer's replies and messages", "The policy's payment history"],
         "sources": ["icobs27", "fg21", "fca_col", "bacs_codes"],
         "assumptions": ["How simulated customers reply (rates in docs/credit-control.md) is illustrative",
                         "A re-presented Direct Debit is paid about a third of the time (illustrative)"],
         "limits": ["Simulated customers and a simulated bank", "Letters only: no phone calls in the simulation",
                    "Lower cover in the simulation halves cover and premium; a real reduction is repriced"],
         "human": "The Customer care lead signs before any customer showing signs of difficulty loses cover. A Credit control manager decides a holiday over 3 months or a second within 12 months; the AI never refuses support. An Underwriter decides a restart after 3 months where health has changed. Simulated and labelled, or the visitor.",
         "code": [REPO + "engine/insurer/agents/credit_control.py", REPO + "engine/insurer/credit.py", REPO + "engine/insurer/sim/payers.py",
                  REPO + "site/js/closure.js", REPO + "docs/credit-control.md"],
         "tests": [REPO + "engine/tests/test_credit_control.py", REPO + "gateway/test/closure.test.js", REPO + "tests/test_closure_matches_engine.py"]},
        {"id": "collections", "name": "Collections and the money trail", "version": "collections " + AGENTS["collections"].version
         + ", finance " + AGENTS["finance"].version, "served_by": rules, "agent": "collections",
         "purpose": "Each night, for one simulated month: collects every premium by Direct Debit through a simulated bank, matches money that arrives by bank transfer, reconciles the bank to the books and closes the month. Every piece of the team's work is a ticket in one work queue, with an owner and a due time, and the team's measures (speed, quality, fairness, cost, human load) are published each night.",
         "inputs": ["Every policy in force and its Direct Debit instruction", "The simulated bank's statement and unpaid report"],
         "sources": ["fca_col", "bacs_codes", "dd_guarantee"],
         "assumptions": ["A life premium is missed by about 0.3 of the people who miss any bill, as with rent and mortgages",
                         "Missing bills follows the same deprivation gradient as not coping financially",
                         "Difficulty lasts about three months; the reason-code shares and planted-problem rates are illustrative"],
         "limits": ["A simulated bank, not a real one: no real payments", "The AI may only pick between policies that owe exactly the amount; in the nightly run the rules decide",
                    "Time moves in monthly rounds, so the simulated people sign once a month; a live team would run rounds daily"],
         "human": "The Chief Finance Officer signs any month whose close doesn't pass every check. A Finance manager decides money nobody could match for 30 days. Both simulated and labelled.",
         "code": [REPO + "engine/insurer/agents/collections.py", REPO + "engine/insurer/money.py", REPO + "engine/insurer/sim/bank.py",
                  REPO + "engine/insurer/queue.py", REPO + "site/js/reconcile.js", REPO + "docs/collections.md", REPO + "docs/back-office-pattern.md"],
         "tests": [REPO + "engine/tests/test_collections.py", REPO + "engine/tests/test_queue.py", REPO + "tests/test_reconcile_matches_engine.py",
                   REPO + "engine/insurer/team_check.py", REPO + "gateway/test/ops.test.js"]},
        {"id": "finance", "name": "The books: general ledger and monthly accounts", "version": "finance " + AGENTS["finance"].version,
         "served_by": rules, "agent": "finance",
         "purpose": "Every pound the company receives, owes or pays is posted to one double-entry ledger by the agent that handled it. Each month: a trial balance, profit and loss, balance sheet and own-funds bridge, and the ledger checked against the bank, the policies, the claims register, the investments and the actuarial valuation.",
         "inputs": ["Every money event as it happens: collections, bank lines, claims, payments, investments, the valuation"],
         "sources": ["boe"],
         "assumptions": ["Premiums recognised when billed; unpaid premiums carried with a full allowance",
                         "Reserves are the Actuarial agent's, net of reinsurance; the treaty settles each month"],
         "limits": ["Simplified accounts, not IFRS 17 or Solvency UK (section 21 adds simplified versions)", "No tax yet (section 21)"],
         "human": "The Chief Finance Officer signs any month where the ledger disagrees with a record. Simulated and labelled.",
         "code": [REPO + "engine/insurer/books.py", REPO + "engine/insurer/money.py", REPO + "docs/finance.md"],
         "tests": [REPO + "engine/tests/test_books.py"]},
        {"id": "payables", "name": "Paying suppliers", "version": "payables " + AGENTS["payables"].version + ", finance " + AGENTS["finance"].version,
         "served_by": rules, "agent": "payables",
         "purpose": "Checks every supplier invoice against its contract and the budget, approves it within the agent's limit or sends it to a person, and pays what falls due each Friday, only to the bank details on file.",
         "inputs": ["Invoices from eight fictional suppliers", "The contract file: prices, bank details and phone numbers", "The yearly budget (the published expense formula)"],
         "sources": [],
         "assumptions": ["The suppliers' prices split the published expense formula", "Planted problem rates (duplicates, over-contract, no contract, bank-detail fraud) are illustrative"],
         "limits": ["Fictional suppliers and a simulated bank", "Expenses are recognised when an invoice is approved"],
         "human": "A Finance manager signs invoices over £5,000 and decides anything outside a contract; the CFO signs over £25,000. A Finance manager calls a supplier back on the number on file before any bank details change. A claim over £250,000 is signed by a second Claims person. All simulated and labelled.",
         "code": [REPO + "engine/insurer/agents/payables.py", REPO + "engine/insurer/payables.py", REPO + "engine/insurer/sim/suppliers.py", REPO + "docs/finance.md"],
         "tests": [REPO + "engine/tests/test_payables.py"]},
        {"id": "capital", "name": "Capital, cash and reinsurance", "version": "finance " + AGENTS["finance"].version + ", actuarial " + AGENTS["actuarial"].version,
         "served_by": rules, "agent": "finance",
         "purpose": "Each month: where the company stands on the capital ladder, a 12-month solvency projection under four bands, whether cash covers three months of claims and costs, and each December a review of eight reinsurance options on cost and capital.",
         "inputs": ["The month's valuation, revalued by the Actuarial agent on each band's deaths", "The recent trend in own funds and the growth of the capital requirement", "Every reinsurance option, valued on the whole book"],
         "sources": ["boe", "ons_life"],
         "assumptions": ["Ladder: 150% capital plan, 130% slow sales and reinsure more, 110% recovery plan, 100% regulator told the same day",
                         "The projection follows the recent trend and revalues the reserves at the next yearly mortality review",
                         "Reinsurance terms (quota share up to 80%, a £500,000 surplus retention, 10% commission) are illustrative"],
         "limits": ["A simple projection, not a full month-by-month model of the book", "A change of treaty moves reserves at the company's own valuation; real in-force deals are negotiated",
                    "Raising capital is a simulated payment by the owners"],
         "human": "Every move on the ladder is signed by the Chief Finance Officer and then the board; the reinsurance choice by the Chief Actuary and then the CFO, two different people. Telling the regulator below 100% is never held for a signature. All simulated and labelled.",
         "code": [REPO + "engine/insurer/agents/capital_rules.py", REPO + "engine/insurer/capital.py", REPO + "engine/insurer/reinsurance.py", REPO + "docs/finance.md"],
         "tests": [REPO + "engine/tests/test_capital.py"]},
        {"id": "analytics", "name": "Company data and the monthly commentary", "version": models["staff"] + " writes, " + models["checker"] + " checks",
         "served_by": "Fixed rules build the figures; open-weights AI writes the commentary, with the rules' version as the fallback", "agent": "finance",
         "purpose": "Each night: one row of figures per simulated month, each with a published definition, checked against the books; then a short board commentary on the month.",
         "inputs": ["The decision ledger and the month's published figures", "Company-level figures only: nothing about any visitor"],
         "sources": ["fca_col", "ons_life"],
         "assumptions": ["Every figure is worked out from the ledger, so the same seed gives the same figures", "The five-year view runs the same company on, under three seeds"],
         "limits": ["The number rule checks numbers, not words: misleading wording with correct numbers is left to the checker model", "Simulated company: no real customers or money"],
         "human": "None needed to run it. Changing what a published measure means goes to David under the change reviewer.",
         "code": [REPO + "engine/insurer/analytics.py", REPO + "gateway/src/analytics.js", REPO + "site/js/analytics.js", REPO + "docs/analytics.md"],
         "tests": [REPO + "engine/tests/test_analytics.py", REPO + "gateway/test/analytics.test.js", REPO + "tests/test_analytics_matches_engine.py"]},
        {"id": "back_office", "name": "Reserving, solvency and investment", "version": "actuarial " + AGENTS["actuarial"].version,
         "served_by": rules, "agent": "actuarial",
         "purpose": "Each night, one simulated month on the whole book: reserves, the solvency ratio, investments matched to liabilities, quarterly returns and an audit sample.",
         "inputs": ["Every policy in force, synthetic and visitors' (anonymised)", "Gilt yield curves"],
         "sources": ["boe", "ons_life", "census"],
         "assumptions": ["Risk appetite: solvency at or above 150%", "Assets held in gilts matched to the policies' cash flows",
                         "Cash at least three months of claims and costs (section 19)"],
         "limits": ["Simplified capital model, not a full Solvency UK standard formula", "Fake money throughout"],
         "human": "The Chief Actuary signs basis changes; the Chief Finance Officer signs returns; the Chief Investment Officer signs anything outside the mandate (including cash above 20% after a run of large claims). All simulated and labelled.",
         "code": [REPO + "engine/insurer/agents/actuarial.py", REPO + "engine/insurer/sim/nightly.py", REPO + "docs/back-office.md"],
         "tests": [REPO + "engine/tests/test_nightly.py", REPO + "engine/tests/test_full.py"]},
        {"id": "checkers", "name": "Independent checks", "version": models["checker"],
         "served_by": "Open-weights AI (a different model family from the working agents), with fixed rules first", "agent": "risk_compliance",
         "purpose": "Checks the working agents' AI readings, and each night's back-office results.",
         "inputs": ["The working agent's answer, or company-level figures only"],
         "sources": [],
         "assumptions": ["A different model family is less likely to make the same mistake"],
         "limits": ["The rule-based checks caught every planted error in the validation report; the AI checker's own catch rate needs recorded live calls and is not measured yet"],
         "human": "Findings go to the Chief Risk Officer (simulated).",
         "code": [REPO + "gateway/src/ops.js", REPO + "engine/insurer/agents/risk_compliance.py"],
         "tests": [REPO + "gateway/test/ops.test.js"]},
    ]


REPORT = {"pricing": "pricing", "underwriting": "underwriting", "health_reading": "live-ai", "onboarding": "operations",
          "customer_service": "customer-service", "claims": "claims", "closure": "operations", "collections": "collections", "finance": "finance", "payables": "finance", "capital": "finance", "credit_control": "credit-control", "analytics": "analytics", "back_office": "reserving",
          "checkers": "checkers"}


def main() -> None:
    models = gateway_models()
    cs = cards(models)
    for c in cs:
        c["validation"] = f"{REPO}docs/validation/{REPORT[c['id']]}.md"
    data = {"models": models, "agents": agents(), "cards": cs, "sources": SOURCES,
            "validation_note": "Every report regenerates with one command: python scripts/validate.py. Evidence pack: "
                               + REPO + "docs/evidence-pack.md"}
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
