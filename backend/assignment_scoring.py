"""Assignment scoring boundary. This module deliberately has no storage imports."""

from assignment_evidence import AssignmentPublicEvidence


class AssignmentPolicyPending(Exception):
    """Raised until the formal Assignment scoring policy has been approved."""


def score_assignment(evidence: AssignmentPublicEvidence) -> None:
    """Validate the boundary, then fail closed without producing a formal grade."""
    if not isinstance(evidence, AssignmentPublicEvidence):
        raise TypeError("score_assignment requires AssignmentPublicEvidence")
    raise AssignmentPolicyPending("POLICY_APPROVAL_PENDING")
