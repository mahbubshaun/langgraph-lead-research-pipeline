from fastapi import APIRouter

from app.db.database import get_analytics
from app.schemas import AnalyticsResponse

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("", response_model=AnalyticsResponse)
def read_analytics():
    return get_analytics()
