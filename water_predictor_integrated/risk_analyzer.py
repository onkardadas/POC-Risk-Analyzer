"""
RISK ANALYZER MODULE
======================
Converts the "flags" (violations) from the Rule Engine into a simple
numeric "risk score", so an engineer can see at a glance how risky an
element is — without needing to read every individual rule.

In simple terms: this module just counts and weighs things. Each
violation is given points based on its severity, the total is capped
at 0-100, and a Low/Medium/High label is assigned.
"""

SEVERITY_WEIGHTS = {
    "HIGH": 40,
    "MEDIUM": 20,
    "LOW": 10,
}

HIGH_THRESHOLD = 50
MEDIUM_THRESHOLD = 20


def calculate_risk_score(flags: list) -> int:
    """
    Takes a list of flags and calculates a total risk score (0-100).
    """
    score = sum(SEVERITY_WEIGHTS.get(flag["severity"], 0) for flag in flags)
    return min(score, 100)


def risk_level(score: int) -> str:
    """
    Converts a numeric score into a Low / Medium / High label.
    """
    if score >= HIGH_THRESHOLD:
        return "HIGH"
    elif score >= MEDIUM_THRESHOLD:
        return "MEDIUM"
    else:
        return "LOW"
