from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..database import get_db
from ..services.analytics_service import AnalyticsFilters, get_dashboard_data

router = APIRouter()


@router.get("/healthz")
def healthz(db: Session = Depends(get_db)) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


@router.get("/api/analytics/summary")
def analytics_summary(
    department_id: int | None = Query(default=None),
    category_id: int | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    filters = AnalyticsFilters(
        department_id=department_id,
        category_id=category_id,
        start_date=start_date,
        end_date=end_date,
    )
    data = get_dashboard_data(db, filters)
    return {
        "cards": data["cards"],
        "charts": data["charts"],
        "engagement": data["engagement"],
        "top_performers": data["top_performers"],
    }
