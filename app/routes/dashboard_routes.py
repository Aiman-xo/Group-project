
from fastapi import APIRouter, Depends,Query
from sqlalchemy.orm import Session
from app.schemas.dashboard_schema import CompetitorActivityResponse,CompetitorSnapshotResponse
from app.service.dashboard_service import get_competitor_activity_series,get_competitor_snapshot
from app.core.multitenancy import get_authorized_tenant_db,get_current_company 
from app.models.company_model import Company
from app.schemas.dashboard_schema import CompetitorActivityResponse,DashboardSummaryResponse
from app.service.dashboard_service import get_competitor_activity_series,get_dashboard_summary
from app.core.multitenancy import get_authorized_tenant_db

router = APIRouter(
    prefix="/dashboard",
    tags=["Dashboard Datas"]
)

@router.get('/competitor-graph',response_model=CompetitorActivityResponse)
def get_dashboard_datas(db:Session = Depends(get_authorized_tenant_db),range:str = Query("30d", regex="^(7d|30d|90d)$")):
    return get_competitor_activity_series(db=db,range=range)

@router.get('/competitor-snapshot', response_model=CompetitorSnapshotResponse)
def get_competitor_snapshot_data(
    db: Session = Depends(get_authorized_tenant_db),
    current_company: Company = Depends(get_current_company),
):
    snapshots = get_competitor_snapshot(db=db)
    return CompetitorSnapshotResponse(competitors=snapshots)
@router.get(
    "/summary",
    response_model=DashboardSummaryResponse
)
def get_dashboard_summary_data(
    db: Session = Depends(get_authorized_tenant_db),
):
    return get_dashboard_summary(
        db=db
    )
