"""Medical Intake Agent: puts the health declaration in the vault and builds a structured summary.

Only the vault key and a count of facts leave this agent. The summary itself
stays in the vault.
"""

from __future__ import annotations

from ..schema import Case, HealthDeclaration
from .base import Agent, AgentContext


class MedicalIntakeAgent(Agent):
    name = "medical_intake"
    version = "0.1.0"
    owner = "SMF23 Chief Underwriting Officer"

    def run(self, case: Case, ctx: AgentContext):
        decl: HealthDeclaration = ctx.inputs["health"]
        bmi = round(decl.weight_kg / (decl.height_cm / 100) ** 2, 1)
        summary = {
            "bmi": bmi,
            "smoker": decl.smoker,
            "units_alcohol_per_week": decl.units_alcohol_per_week,
            "conditions": [
                {"code": c.code, "years_since_diagnosis": c.years_since_diagnosis, "controlled": c.controlled}
                for c in decl.conditions
            ],
            "family_history_early_heart_disease": decl.family_history_early_heart_disease,
        }
        key = ctx.vault.put(self.name, case.case_id, summary, purpose="underwriting")
        return self.result(
            {"health_ref": key, "facts": 4 + len(decl.conditions)},
            ["SUMMARY_STORED_IN_VAULT"],
        )
