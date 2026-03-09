from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException

from app.auth import verify_api_key
from app.database import get_db
from app.models import ClassifyRequest, ReviewAction
from app.agent.pipeline import classify_single, classify_batch

router = APIRouter(
    prefix="/api/classify",
    tags=["classification"],
    dependencies=[Depends(verify_api_key)],
)


@router.post("")
def run_classification(req: ClassifyRequest):
    """Classify a single provider or run a batch classification."""
    if req.batch:
        return classify_batch()

    if req.provider_id is None:
        raise HTTPException(status_code=400, detail="provider_id is required for single classification")

    return classify_single(req.provider_id)


@router.get("/review-queue")
def list_review_queue():
    """List all providers awaiting human review."""
    with get_db() as conn:
        rows = conn.execute(
            """SELECT rq.*, p.name as provider_name, p.bio, p.services
               FROM review_queue rq
               JOIN providers p ON p.id = rq.provider_id
               WHERE rq.status = 'pending'
               ORDER BY rq.created_at DESC"""
        ).fetchall()
        return [dict(r) for r in rows]


@router.post("/review-queue/{provider_id}/resolve")
def resolve_review(provider_id: int, action: ReviewAction):
    """Human reviewer approves or corrects a classification."""
    with get_db() as conn:
        review = conn.execute(
            "SELECT * FROM review_queue WHERE provider_id = ? AND status = 'pending'",
            (provider_id,),
        ).fetchone()
        if not review:
            raise HTTPException(status_code=404, detail="No pending review for this provider")

        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

        conn.execute(
            """UPDATE review_queue
               SET status = 'resolved', final_category = ?, reviewed_by = ?, resolved_at = ?
               WHERE provider_id = ? AND status = 'pending'""",
            (action.final_category, action.reviewed_by, now, provider_id),
        )

        conn.execute(
            """UPDATE providers
               SET category = ?, classification_status = 'classified',
                   classification_confidence = 1.0, updated_at = ?
               WHERE id = ?""",
            (action.final_category, now, provider_id),
        )

        return {"status": "resolved", "provider_id": provider_id, "category": action.final_category}


@router.get("/logs/{provider_id}")
def get_classification_logs(provider_id: int):
    """View classification history for a provider."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM classification_logs WHERE provider_id = ? ORDER BY created_at DESC",
            (provider_id,),
        ).fetchall()
        if not rows:
            raise HTTPException(status_code=404, detail="No classification logs found")
        return [dict(r) for r in rows]
