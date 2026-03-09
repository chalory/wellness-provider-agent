import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query

from app.auth import verify_api_key
from app.database import get_db
from app.models import ProviderCreate, ProviderUpdate, ProviderResponse

router = APIRouter(
    prefix="/api/providers",
    tags=["providers"],
    dependencies=[Depends(verify_api_key)],
)


def row_to_provider(row) -> ProviderResponse:
    return ProviderResponse(
        id=row["id"],
        name=row["name"],
        email=row["email"],
        bio=row["bio"],
        services=json.loads(row["services"]),
        certifications=json.loads(row["certifications"]),
        category=row["category"],
        classification_confidence=row["classification_confidence"],
        classification_status=row["classification_status"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


@router.post("", response_model=ProviderResponse, status_code=201)
def create_provider(provider: ProviderCreate):
    with get_db() as conn:
        existing = conn.execute(
            "SELECT id FROM providers WHERE email = ?", (provider.email,)
        ).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="Provider with this email already exists")

        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        cursor = conn.execute(
            """INSERT INTO providers (name, email, bio, services, certifications, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                provider.name,
                provider.email,
                provider.bio,
                json.dumps(provider.services),
                json.dumps(provider.certifications),
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM providers WHERE id = ?", (cursor.lastrowid,)).fetchone()
        return row_to_provider(row)


@router.get("", response_model=list[ProviderResponse])
def list_providers(
    category: str | None = Query(default=None),
    status: str | None = Query(default=None),
):
    with get_db() as conn:
        clauses, params = [], []
        if category:
            clauses.append("category = ?")
            params.append(category)
        if status:
            clauses.append("classification_status = ?")
            params.append(status)

        where = " AND ".join(clauses) if clauses else "1=1"
        rows = conn.execute(
            f"SELECT * FROM providers WHERE {where} ORDER BY created_at DESC", params
        ).fetchall()
        return [row_to_provider(r) for r in rows]


@router.get("/{provider_id}", response_model=ProviderResponse)
def get_provider(provider_id: int):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM providers WHERE id = ?", (provider_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Provider not found")
        return row_to_provider(row)


@router.put("/{provider_id}", response_model=ProviderResponse)
def update_provider(provider_id: int, updates: ProviderUpdate):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM providers WHERE id = ?", (provider_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Provider not found")

        fields = {}
        if updates.name is not None:
            fields["name"] = updates.name
        if updates.bio is not None:
            fields["bio"] = updates.bio
        if updates.services is not None:
            fields["services"] = json.dumps(updates.services)
        if updates.certifications is not None:
            fields["certifications"] = json.dumps(updates.certifications)
        if updates.category is not None:
            fields["category"] = updates.category

        if not fields:
            raise HTTPException(status_code=400, detail="No fields to update")

        fields["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        set_clause = ", ".join(f"{k} = ?" for k in fields)
        values = list(fields.values()) + [provider_id]

        conn.execute(f"UPDATE providers SET {set_clause} WHERE id = ?", values)
        row = conn.execute("SELECT * FROM providers WHERE id = ?", (provider_id,)).fetchone()
        return row_to_provider(row)


@router.delete("/{provider_id}", status_code=204)
def delete_provider(provider_id: int):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM providers WHERE id = ?", (provider_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Provider not found")
        conn.execute("DELETE FROM providers WHERE id = ?", (provider_id,))
