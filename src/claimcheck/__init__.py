"""claimcheck: claim-level verification of AI-written legal text against a source corpus."""

from .audit import AuditLog, verify_chain
from .corpus import Case, Corpus
from .models import Citation, Claim, Finding, Report, Status
from .verify import LexicalJudge, Verifier

__all__ = [
    "AuditLog",
    "Case",
    "Citation",
    "Claim",
    "Corpus",
    "Finding",
    "LexicalJudge",
    "Report",
    "Status",
    "Verifier",
    "verify_chain",
]
__version__ = "0.1.0"
