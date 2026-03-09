import json
import hashlib
import logging

from openai import OpenAI, RateLimitError, APIError
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from app.config import OPENAI_API_KEY, WELLNESS_CATEGORIES
from app.models import ClassificationResult

logger = logging.getLogger(__name__)

client = OpenAI(api_key=OPENAI_API_KEY)

SYSTEM_PROMPT = f"""You are a wellness provider classification agent.

Classify each provider into exactly ONE category from this list:
{json.dumps(WELLNESS_CATEGORIES)}

Category definitions:
- therapy: Licensed therapists, counselors, psychologists, LCSW, LMFT, CBT/DBT practitioners
- coaching: Life coaches, career coaches, wellness coaches, health coaches (non-licensed)
- nutrition: Dietitians, nutritionists, RDN, food therapists, meal planning specialists
- bodywork: Massage therapists, chiropractors, craniosacral, myofascial release, LMT/RMT
- energy_healing: Reiki practitioners, acupuncturists, sound healers, crystal healers, chakra work
- fitness: Personal trainers, yoga instructors, pilates, group fitness, NASM/ACE certified
- meditation: Meditation teachers, mindfulness instructors, breathwork facilitators
- integrative_medicine: Naturopaths, functional medicine, holistic MDs, ayurvedic practitioners

Return a JSON object with these exact fields:
- "category": one of the allowed categories
- "confidence": a float from 0.0 to 1.0
- "reasoning": a brief explanation of why this category was chosen

If the provider's profile is ambiguous or could fit multiple categories equally well, lower
your confidence score accordingly. Never guess — a low confidence score is better than a
wrong classification."""


def hash_input(name: str, bio: str, services: list[str]) -> str:
    raw = f"{name}|{bio}|{'|'.join(sorted(services))}".lower().strip()
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


@retry(
    retry=retry_if_exception_type(RateLimitError),
    wait=wait_exponential(multiplier=2, min=2, max=30),
    stop=stop_after_attempt(3),
    before_sleep=lambda retry_state: logger.warning(
        f"Rate limited by OpenAI, retrying in {retry_state.next_action.sleep}s "
        f"(attempt {retry_state.attempt_number}/3)"
    ),
)
def call_openai(name: str, bio: str, services: list[str], certifications: list[str]) -> dict:
    """Call OpenAI with retry logic for rate limits. Returns raw parsed JSON + token count."""
    user_content = (
        f"Name: {name}\n"
        f"Bio: {bio}\n"
        f"Services: {', '.join(services) if services else 'Not specified'}\n"
        f"Certifications: {', '.join(certifications) if certifications else 'Not specified'}"
    )

    try:
        completion = client.chat.completions.create(
            model="gpt-4o",
            response_format={"type": "json_object"},
            temperature=0.1,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
        )
    except RateLimitError:
        raise  # let tenacity handle retry
    except APIError as e:
        logger.error(f"OpenAI API error: {e}")
        raise RuntimeError(f"OpenAI API error: {e.message}") from e

    raw = completion.choices[0].message.content
    tokens = completion.usage.total_tokens if completion.usage else 0

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse OpenAI response: {raw}")
        raise ValueError(f"Model returned invalid JSON: {e}") from e

    return {"parsed": parsed, "raw": raw, "tokens": tokens}


def classify_provider(
    name: str,
    bio: str,
    services: list[str],
    certifications: list[str],
) -> tuple[ClassificationResult, str, int]:
    """
    Classify a wellness provider using OpenAI.

    Returns:
        (ClassificationResult, input_hash, tokens_used)

    Raises:
        ValueError: if model output is malformed
        RuntimeError: if OpenAI API fails after retries
    """
    input_hash = hash_input(name, bio, services)

    result = call_openai(name, bio, services, certifications)
    parsed = result["parsed"]

    if "category" not in parsed or "confidence" not in parsed:
        raise ValueError(f"Model response missing required fields: {parsed}")

    category = parsed["category"]
    if category not in WELLNESS_CATEGORIES:
        raise ValueError(f"Model returned unknown category: {category}")

    confidence = float(parsed["confidence"])
    if not 0.0 <= confidence <= 1.0:
        raise ValueError(f"Confidence out of range: {confidence}")

    classification = ClassificationResult(
        category=category,
        confidence=confidence,
        reasoning=parsed.get("reasoning", ""),
    )

    return classification, input_hash, result["tokens"]
