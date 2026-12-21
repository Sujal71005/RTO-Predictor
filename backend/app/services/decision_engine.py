from typing import Any, Dict

from app.models.seller import Seller, default_intervention_rules

# Policy safeguard: these actions are NEVER allowed as automated outcomes from risk scores
DISALLOWED_AUTOMATIC_ACTIONS = {"auto_cancel", "auto_reject", "block_customer"}


def evaluate_risk_decision(probability: float, seller: Seller) -> Dict[str, Any]:
    """
    Separate Risk Decision Engine:
    Maps calibrated RTO probability -> LOW / MEDIUM / HIGH category using the seller's
    configurable thresholds, then applies seller-defined intervention policy rules.
    Never automatically rejects or cancels an order based solely on predicted risk.
    """
    low_t = float(seller.low_risk_threshold)
    high_t = float(seller.high_risk_threshold)

    if probability < low_t:
        category = "LOW"
    elif probability < high_t:
        category = "MEDIUM"
    else:
        category = "HIGH"

    rules = seller.intervention_rules or default_intervention_rules()
    tier_rule = rules.get(category) or default_intervention_rules()[category]

    recommended = str(tier_rule.get("recommended_action", "manual_review"))
    if recommended in DISALLOWED_AUTOMATIC_ACTIONS:
        recommended = "manual_review"

    return {
        "risk_category": category,
        "suggested_action": recommended,
        "policy_description": tier_rule.get("description", ""),
        "secondary_actions": tier_rule.get("secondary_actions", []),
        "thresholds_used": {
            "low_risk_threshold": low_t,
            "high_risk_threshold": high_t,
            "provisional": bool(seller.thresholds_are_provisional),
        },
    }
