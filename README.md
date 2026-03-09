# Wellness Provider Agent

AI-powered provider classification and scheduling system for wellness platforms. Automatically categorizes wellness providers (therapists, coaches, nutritionists, etc.) using OpenAI, routes low-confidence results to a human review queue, and integrates with Google Calendar for booking management.

## Architecture

```
Client (API key auth)
  │
  ▼
FastAPI REST API
  ├── /api/providers     → CRUD for wellness providers
  ├── /api/classify      → AI classification (single + batch)
  │     ├── Preprocess   → normalize text, expand abbreviations
  │     ├── Classify     → OpenAI gpt-4o (structured JSON output)
  │     ├── Validate     → confidence threshold check
  │     └── Route        → auto-apply or → review queue
  ├── /api/classify/review-queue  → human review workflow
  └── /health
  │
  ▼
SQLite (providers, classification_logs, review_queue)
  │
  ▼
Google Calendar API (availability, booking, cancellation)
```

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env    # fill in OPENAI_API_KEY and API_KEY
```

## Run

```bash
uvicorn app.main:app --reload --port 8000
```

## Test

```bash
pytest tests/ -v
```

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/providers` | Create a provider |
| GET | `/api/providers` | List providers (filter by category, status) |
| GET | `/api/providers/:id` | Get a provider |
| PUT | `/api/providers/:id` | Update a provider |
| DELETE | `/api/providers/:id` | Delete a provider |
| POST | `/api/classify` | Classify single or batch |
| GET | `/api/classify/review-queue` | List pending reviews |
| POST | `/api/classify/review-queue/:id/resolve` | Resolve a review |
| GET | `/api/classify/logs/:id` | Classification audit log |

## Key Design Decisions

- **Confidence threshold (0.7)**: Classifications above 0.7 are auto-applied; below routes to human review queue
- **Idempotency**: Input hashing prevents re-classifying unchanged providers; already-classified providers are skipped
- **Rate limit handling**: Exponential backoff with tenacity (2s → 4s → 8s, max 3 retries)
- **Batch limits**: Max 200 providers per batch run to prevent runaway API costs
- **Preprocessing**: Text normalization + abbreviation expansion before sending to the model
- **Audit trail**: Every classification attempt is logged with input hash, model response, confidence, and token usage
