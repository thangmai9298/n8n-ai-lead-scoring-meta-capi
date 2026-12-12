"""Unit tests for Meta CAPI normalizer and LLM lead score validator."""
import hashlib
import unittest

from src.capi_normalizer import (
    build_deterministic_event_id,
    build_meta_capi_event,
    normalize_email,
    normalize_phone_digits,
    sha256_hash,
    validate_lead_score_payload,
)


class TestCapiNormalizer(unittest.TestCase):
    def test_normalize_email_trims_and_lowercases(self) -> None:
        self.assertEqual(normalize_email("  Alex.Rivera@Example.COM "), "alex.rivera@example.com")

    def test_normalize_email_rejects_invalid(self) -> None:
        with self.assertRaises(ValueError):
            normalize_email("invalid-email")

    def test_normalize_phone_e164_variants(self) -> None:
        self.assertEqual(normalize_phone_digits("+1 (415) 555-0192"), "14155550192")
        self.assertEqual(normalize_phone_digits("0917-024-559", default_country_code="84"), "84917024559")
        self.assertEqual(normalize_phone_digits("(415) 555-0192", default_country_code="1"), "14155550192")

    def test_sha256_hash_matches_spec(self) -> None:
        expected = hashlib.sha256(b"alex@example.com").hexdigest()
        self.assertEqual(sha256_hash("  ALEX@EXAMPLE.COM "), expected)

    def test_deterministic_event_id_is_idempotent(self) -> None:
        id1 = build_deterministic_event_id("lead_123", "QualifiedLead", 1797000000)
        id2 = build_deterministic_event_id(" lead_123 ", "QualifiedLead", 1797000000)
        id3 = build_deterministic_event_id("lead_123", "QualifiedLead", 1797000001)
        self.assertEqual(id1, id2)
        self.assertNotEqual(id1, id3)

    def test_validate_lead_score_payload(self) -> None:
        valid = validate_lead_score_payload({"score": 85, "tier": "HOT", "reasons": ["Budget ready"]})
        self.assertEqual(valid["tier"], "hot")
        with self.assertRaises(ValueError):
            validate_lead_score_payload({"score": 120, "tier": "hot", "reasons": ["Too high"]})
        with self.assertRaises(ValueError):
            validate_lead_score_payload({"score": 50, "tier": "unknown", "reasons": ["Bad tier"]})

    def test_build_meta_capi_event_hashes_pii(self) -> None:
        lead = {
            "lead_id": "lead_99",
            "email": "Alex@Example.com",
            "phone": "+1 415 555 0192",
            "first_name": "Alex",
            "last_name": "Rivera",
            "event_time": 1797000000,
        }
        payload = build_meta_capi_event(lead, {"score": 90, "tier": "hot", "reasons": ["Decision maker"]})
        evt = payload["data"][0]
        self.assertEqual(evt["event_name"], "QualifiedLead")
        self.assertEqual(evt["user_data"]["em"][0], sha256_hash("alex@example.com"))
        self.assertEqual(evt["user_data"]["ph"][0], sha256_hash("14155550192"))
        self.assertEqual(evt["custom_data"]["lead_score"], 90)


if __name__ == "__main__":
    unittest.main()
