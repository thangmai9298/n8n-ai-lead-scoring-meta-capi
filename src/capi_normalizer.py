"""Deterministic PII normalizer, SHA-256 hasher, and Meta CAPI payload builder."""
from __future__ import annotations

import hashlib
import json
import re
import sys
from typing import Any

VALID_TIERS = {"hot", "warm", "cold"}


def normalize_email(email: str) -> str:
    """Normalize email per Meta CAPI spec (trimmed, lowercase, basic format check)."""
    cleaned = email.strip().lower()
    if not cleaned or "@" not in cleaned or "." not in cleaned.split("@", 1)[1]:
        raise ValueError(f"Invalid email address: {email!r}")
    return cleaned


def normalize_phone_digits(phone: str, default_country_code: str = "1") -> str:
    """Normalize a phone string to digits-only international format without leading '+'."""
    raw = phone.strip()
    if not raw:
        raise ValueError("Phone number cannot be empty.")
    digits = re.sub(r"\D", "", raw)
    if not digits:
        raise ValueError(f"Phone contains no digits: {phone!r}")
    if raw.startswith("+"):
        return digits
    if digits.startswith("0") and default_country_code:
        return f"{default_country_code}{digits.lstrip('0')}"
    if len(digits) == 10 and default_country_code:
        return f"{default_country_code}{digits}"
    return digits


def sha256_hash(value: str) -> str:
    """Return lowercase hex SHA-256 digest of a normalized UTF-8 string."""
    return hashlib.sha256(value.strip().lower().encode("utf-8")).hexdigest()


def build_deterministic_event_id(lead_id: str, event_name: str, event_time: int) -> str:
    """Build an idempotent 32-char event_id so webhook retries do not double-count."""
    seed = f"{lead_id.strip()}:{event_name.strip()}:{int(event_time)}"
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:32]


def validate_lead_score_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate structured LLM lead qualification JSON output."""
    if not isinstance(payload, dict):
        raise ValueError("LLM score payload must be a dictionary.")
    score = payload.get("score")
    tier = payload.get("tier")
    reasons = payload.get("reasons")
    if not isinstance(score, int) or isinstance(score, bool) or not (0 <= score <= 100):
        raise ValueError(f"Score must be an integer between 0 and 100, got {score!r}")
    if not isinstance(tier, str) or tier.lower() not in VALID_TIERS:
        raise ValueError(f"Tier must be one of {sorted(VALID_TIERS)}, got {tier!r}")
    if not isinstance(reasons, list) or not reasons or not all(isinstance(r, str) and r.strip() for r in reasons):
        raise ValueError("Reasons must be a non-empty list of strings.")
    return {"score": score, "tier": tier.lower(), "reasons": [r.strip() for r in reasons]}


def build_meta_capi_event(
    lead: dict[str, Any],
    score_result: dict[str, Any],
    event_name: str = "QualifiedLead",
    default_country_code: str = "1",
) -> dict[str, Any]:
    """Construct a Meta Conversions API event payload with hashed PII."""
    lead_id = str(lead.get("lead_id", "")).strip()
    if not lead_id:
        raise ValueError("lead_id is required.")
    event_time = int(lead.get("event_time", 0))
    if event_time <= 0:
        raise ValueError("event_time must be a positive Unix timestamp.")

    validated = validate_lead_score_payload(score_result)
    user_data: dict[str, list[str]] = {}
    if lead.get("email"):
        user_data["em"] = [sha256_hash(normalize_email(str(lead["email"])))]
    if lead.get("phone"):
        user_data["ph"] = [sha256_hash(normalize_phone_digits(str(lead["phone"]), default_country_code))]
    if lead.get("first_name"):
        user_data["fn"] = [sha256_hash(str(lead["first_name"]))]
    if lead.get("last_name"):
        user_data["ln"] = [sha256_hash(str(lead["last_name"]))]
    if not user_data:
        raise ValueError("At least one user identifier is required in user_data.")

    return {
        "data": [
            {
                "event_name": event_name,
                "event_time": event_time,
                "event_id": build_deterministic_event_id(lead_id, event_name, event_time),
                "action_source": "system_generated",
                "user_data": user_data,
                "custom_data": {
                    "lead_score": validated["score"],
                    "tier": validated["tier"],
                    "source": str(lead.get("source", "crm_webhook")),
                },
            }
        ]
    }


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if not args:
        print("Usage: python3 -m src.capi_normalizer <sample_lead_payload.json>", file=sys.stderr)
        return 1
    with open(args[0], "r", encoding="utf-8") as f:
        lead = json.load(f)
    event = build_meta_capi_event(lead, lead["llm_evaluation"])
    print(json.dumps(event, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
