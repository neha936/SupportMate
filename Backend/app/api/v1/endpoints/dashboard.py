from fastapi import APIRouter, Depends

from app.dependencies import get_ticket_service
from app.schemas.ticket_schema import DashboardAnalyticsResponse, DashboardStatsResponse
from app.services.ticket_service import TicketService

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/stats", response_model=DashboardStatsResponse)
def get_dashboard_stats(
    service: TicketService = Depends(get_ticket_service),
) -> DashboardStatsResponse:
    return service.get_dashboard_stats()


@router.get("/analytics", response_model=DashboardAnalyticsResponse)
def get_dashboard_analytics(
    service: TicketService = Depends(get_ticket_service),
) -> DashboardAnalyticsResponse:
    return service.get_dashboard_analytics()
