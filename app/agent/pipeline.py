import json
import re
import logging
from datetime import datetime, timezone

from app.database import get_db
from app.config import CONFIDENCE_THRESHOLD, BATCH_SIZE_LIMIT
from app.agent.classifier import classify_provider

logger = logging.getLogger(__name__)


# --- Preprocessing ---

def normalize_text(text: str) -> str:
    """Strip excess whitespace, normalize unicode, remove control characters."""
    if not text:
        return ""
    text = re.sub(r"\s+", " ", text).strip()
    text = text.replace("\u00a0", " ")  # non-breaking space
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)  # control chars
    return text


def normalize_list(items: str | list) -> list[str]:
    """Parse a JSON list or comma-separated string into a clean list."""
    if isinstance(items, str):
        try:
            items = json.loads(items)
        except (json.JSONDecodeError, TypeError):
            items = [s.strip() for s in items.split(",") if s.strip()]
    return [normalize_text(item) for item in items if item]


ABBREVIATION_MAP = {
    "pt": "Physical Therapy",
    "rmt": "Registered Massage Therapist",
    "lmt": "Licensed Massage Therapist",
    "rdn": "Registered Dietitian Nutritionist",
    "lcsw": "Licensed Clinical Social Worker",
    "lmft": "Licensed Marriage and Family Therapist",
    "cpt": "Certified Personal Trainer",
    "ryt": "Registered Yoga Teacher",
    "nasm": "NASM Certified",
    "ace": "ACE Certified",
    "nd": "Naturopathic Doctor",
}


def expand_abbreviations(items: list[str]) -> list[str]:
    """Expand known professional abbreviations for better classification."""
    expanded = []
    for item in items:
        lower = item.lower().strip()
        if lower in ABBREVIATION_MAP:
            expanded.append(ABBREVIATION_MAP[lower])
        else:
            expanded.append(item)
    return expanded


def preprocess_provider(row) -> dict:
    """Clean and normalize a provider row before classification."""
    return {
        "name": normalize_text(row["name"]),
        "bio": normalize_text(row["bio"]),
        "services": expand_abbreviations(normalize_list(row["services"])),
        "certifications": expand_abbreviations(normalize_list(row["certifications"])),
    }


# --- Classification Pipeline ---

def classify_single(provider_id: int) -> dict:
    """
    Full pipeline for one provider: fetch -> preprocess -> classify -> persist.

    Returns a dict with status, category, confidence.
    """
    with get_db() as conn:
        row = conn.execute("SELECT * FROM providers WHERE id = ?", (provider_id,)).fetchone()
        if not row:
            raise ValueError(f"Provider {provider_id} not found")

        # Idempotency — skip if already classified
        if row["classification_status"] == "classified":
            return {
                "status": "already_classified",
                "provider_id": provider_id,
                "category": row["category"],
            }

        # Preprocess
        clean = preprocess_provider(row)

        # Classify
        try:
            result, input_hash, tokens = classify_provider(
                name=clean["name"],
                bio=clean["bio"],
                services=clean["services"],
                certifications=clean["certifications"],
            )
        except (ValueError, RuntimeError) as e:
            logger.error(f"Classification failed for provider {provider_id}: {e}")
            conn.execute(
                "UPDATE providers SET classification_status = ?, updated_at = ? WHERE id = ?",
                ("error", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), provider_id),
            )
            return {"status": "error", "provider_id": provider_id, "error": str(e)}

        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

        # Log every classification attempt
        conn.execute(
            """INSERT INTO classification_logs
               (provider_id, input_hash, model_response, category, confidence, auto_applied, tokens_used)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                provider_id,
                input_hash,
                json.dumps({"category": result.category, "confidence": result.confidence, "reasoning": result.reasoning}),
                result.category,
                result.confidence,
                1 if result.confidence >= CONFIDENCE_THRESHOLD else 0,
                tokens,
            ),
        )

        # High confidence -> auto-apply
        if result.confidence >= CONFIDENCE_THRESHOLD:
            conn.execute(
                """UPDATE providers
                   SET category = ?, classification_confidence = ?,
                       classification_status = 'classified', updated_at = ?
                   WHERE id = ?""",
                (result.category, result.confidence, now, provider_id),
            )
            return {
                "status": "classified",
                "provider_id": provider_id,
                "category": result.category,
                "confidence": result.confidence,
            }

        # Low confidence -> send to human review queue
        conn.execute(
            """INSERT OR REPLACE INTO review_queue
               (provider_id, suggested_category, confidence, reason, status, created_at)
               VALUES (?, ?, ?, ?, 'pending', ?)""",
            (provider_id, result.category, result.confidence, result.reasoning, now),
        )
        conn.execute(
            """UPDATE providers
               SET classification_status = 'needs_review', classification_confidence = ?,
                   updated_at = ?
               WHERE id = ?""",
            (result.confidence, now, provider_id),
        )

        return {
            "status": "needs_review",
            "provider_id": provider_id,
            "suggested_category": result.category,
            "confidence": result.confidence,
        }


def classify_batch() -> dict:
    """Classify all pending providers up to BATCH_SIZE_LIMIT."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id FROM providers WHERE classification_status = 'pending' LIMIT ?",
            (BATCH_SIZE_LIMIT,),
        ).fetchall()

    results = {"classified": 0, "needs_review": 0, "errors": 0, "skipped": 0, "details": []}

    for row in rows:
        outcome = classify_single(row["id"])
        status = outcome.get("status", "error")

        if status == "classified":
            results["classified"] += 1
        elif status == "needs_review":
            results["needs_review"] += 1
        elif status == "already_classified":
            results["skipped"] += 1
        else:
            results["errors"] += 1

        results["details"].append(outcome)

    results["total_processed"] = len(rows)
    return results
