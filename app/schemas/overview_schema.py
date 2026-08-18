from typing import Optional

from pydantic import BaseModel


class OverviewMetric(BaseModel):
    value: Optional[float | int] = None
    trend: Optional[str] = None
    available: bool = True


class OverviewResponse(BaseModel):
    competitors_tracked: OverviewMetric
    alerts_this_week: OverviewMetric
    competitor_growth: OverviewMetric
    new_opportunities: OverviewMetric