from pydantic import BaseModel,Field,ConfigDict
from datetime import date, datetime
from uuid import UUID
from decimal import Decimal
from typing import Any, Optional,List, Dict, Any



class ActivityPoint(BaseModel):
    """One point on the chart line."""
    date: date
    score: float
 
 
class CompetitorActivitySeries(BaseModel):
    """One line on the chart — all points for a single competitor."""
    competitor_id: UUID
    competitor_name: str
    points: List[ActivityPoint]
 
 
class CompetitorActivityResponse(BaseModel):
    """What GET /dashboard/competitor-activity actually returns."""
    range: str
    series: List[CompetitorActivitySeries]

class InstagramEngagementSummary(BaseModel):
    our_engagement_rate: Optional[float] = None
    competitor_average: Optional[float] = None
    difference: Optional[float] = None


class DashboardSummaryResponse(BaseModel):
    total_competitors_tracked: int
    total_reports_generated: int
    instagram_engagement: InstagramEngagementSummary