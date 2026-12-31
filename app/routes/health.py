from fastapi import APIRouter, HTTPException

from app.config import settings
from app.db import check_db_health

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check() -> dict[str, str]:
    try:
        db_ok = check_db_health()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database unreachable: {exc}") from exc

    if not db_ok:
        raise HTTPException(status_code=503, detail="Database health check failed")

    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "database": "connected",
    }
