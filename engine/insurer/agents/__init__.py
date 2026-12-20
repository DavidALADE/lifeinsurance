"""All agents: the thirteen from the blueprint, plus Collections (build plan section 13)."""

from .actuarial import ActuarialAgent
from .claims import ClaimsAgent
from .collections import CollectionsAgent
from .customer_service import CustomerServiceAgent
from .finance import FinanceAgent
from .internal_audit import InternalAuditAgent
from .investment import InvestmentAgent
from .medical_intake import MedicalIntakeAgent
from .onboarding import OnboardingAgent
from .pricing import PricingAgent
from .regulatory_reporting import RegulatoryReportingAgent
from .risk_compliance import RiskComplianceAgent
from .sales import SalesAgent
from .underwriting import UnderwritingAgent

AGENTS = {
    a.name: a
    for a in (SalesAgent, MedicalIntakeAgent, UnderwritingAgent, PricingAgent, OnboardingAgent,
              CustomerServiceAgent, ClaimsAgent, InvestmentAgent, ActuarialAgent, FinanceAgent, CollectionsAgent,
              RiskComplianceAgent, RegulatoryReportingAgent, InternalAuditAgent)
}
