"""
app/services/competitor_activity_service.py

Fetches versioned data from InstagramCompetitorProfile and
GoogleAdsComparisonReport, calls compute_growth_score() from app.utils
for each consecutive version pair, and returns the chart series.

No new model. No storage — recalculated live on every call.
"""

import uuid
from datetime import datetime, timedelta, timezone
from typing import List
from sqlalchemy import func

from sqlalchemy.orm import Session

from app.models.competitor_model import (
    Competitor,
    InstagramCompetitorProfile
    )
from app.models.company_model import (
    InstagramAnalysis,
)
from app.models.competetor_analyser import GoogleAdsComparisonReport,CompetitorComparison,InstagramComparisonReport
from app.schemas.dashboard_schema import (
    ActivityPoint,
    CompetitorActivitySeries,
    CompetitorActivityResponse,
)
from app.utils.dashboard_utils import compute_growth_score

RANGE_TO_DAYS = {"7d": 7, "30d": 30, "90d": 90}


# ---------------------------------------------------------------------
# Fetch helpers — pull version history directly from existing models
# ---------------------------------------------------------------------

def _get_ig_versions_in_range(db: Session, competitor_id: uuid.UUID, range_start: datetime):
    """All Instagram versions from range_start onward, plus the one
    version immediately before range_start (to seed the first delta)."""
    in_range = (
        db.query(InstagramCompetitorProfile)
        .filter(
            InstagramCompetitorProfile.competitor_id == competitor_id,
            InstagramCompetitorProfile.created_at >= range_start,
        )
        .order_by(InstagramCompetitorProfile.version)
        .all()
    )

    seed = (
        db.query(InstagramCompetitorProfile)
        .filter(
            InstagramCompetitorProfile.competitor_id == competitor_id,
            InstagramCompetitorProfile.created_at < range_start,
        )
        .order_by(InstagramCompetitorProfile.version.desc())
        .first()
    )

    return ([seed] if seed else []) + in_range


def _get_ads_versions_in_range(db: Session, competitor_id: uuid.UUID, range_start: datetime):
    in_range = (
        db.query(GoogleAdsComparisonReport)
        .filter(
            GoogleAdsComparisonReport.competitor_id == competitor_id,
            GoogleAdsComparisonReport.created_at >= range_start,
        )
        .order_by(GoogleAdsComparisonReport.version)
        .all()
    )

    seed = (
        db.query(GoogleAdsComparisonReport)
        .filter(
            GoogleAdsComparisonReport.competitor_id == competitor_id,
            GoogleAdsComparisonReport.created_at < range_start,
        )
        .order_by(GoogleAdsComparisonReport.version.desc())
        .first()
    )

    return ([seed] if seed else []) + in_range


def _closest_ads_snapshot(ads_versions: List, at_time: datetime):
    """Find the ads version current as of at_time (last one created
    at or before at_time)."""
    candidates = [a for a in ads_versions if a.created_at <= at_time]
    return candidates[-1] if candidates else None


# ---------------------------------------------------------------------
# Main entry point — called directly from the dashboard route
# ---------------------------------------------------------------------

def get_competitor_activity_series(
    db: Session,
    range: str = "30d",
) -> CompetitorActivityResponse:
    """
    For every active competitor, fetches versioned Instagram + Ads data,
    calls compute_growth_score() on each consecutive version pair, and
    returns the result grouped into one series per competitor.
    """
    days = RANGE_TO_DAYS.get(range, 30)
    range_start = datetime.now(timezone.utc) - timedelta(days=days)

    competitors = db.query(Competitor).filter_by(is_active=True).all()
    series_list: List[CompetitorActivitySeries] = []

    for competitor in competitors:
        ig_versions = _get_ig_versions_in_range(db, competitor.id, range_start)
        ads_versions = _get_ads_versions_in_range(db, competitor.id, range_start)

        if not ig_versions:
            continue  # nothing to plot for this competitor yet

        points: List[ActivityPoint] = []
        previous_data = None

        for ig in ig_versions:
            ads_snapshot = _closest_ads_snapshot(ads_versions, ig.created_at)

            current_data = {
                "engagement_rate": ig.engagement_rate,
                "followers_count": ig.followers_count,
                "posting_frequency_per_week": ig.posting_frequency_per_week,
                "active_ads_count": ads_snapshot.active_ads_count if ads_snapshot else None,
            }

            score = compute_growth_score(current_data, previous_data)

            # Only plot points inside the visible range — the "seed"
            # version (before range_start) is used purely to compute
            # the first real delta, not shown itself
            if ig.created_at >= range_start:
                points.append(ActivityPoint(date=ig.created_at.date(), score=float(score)))

            previous_data = current_data

        if points:
            series_list.append(CompetitorActivitySeries(
                competitor_id=competitor.id,
                competitor_name=competitor.company_name,
                points=points,
            ))

    return CompetitorActivityResponse(range=range, series=series_list)


def get_dashboard_summary(
    db: Session,
):

    # 1. TOTAL COMPETITORS TRACKED 

    total_competitors = (
        db.query(func.count(Competitor.id))
        .filter(
            Competitor.is_active == True
        )
        .scalar()
        or 0
    )

    # ==========================================================
    # 2. TOTAL REPORTS GENERATED

    competitor_reports = (
        db.query(func.count(CompetitorComparison.id))
        .filter(
            CompetitorComparison.is_latest == True
        )
        .scalar()
        or 0
    )

    instagram_reports = (
        db.query(func.count(InstagramComparisonReport.id))
        .filter(
            InstagramComparisonReport.is_latest == True
        )
        .scalar()
        or 0
    )

    google_ads_reports = (
        db.query(func.count(GoogleAdsComparisonReport.id))
        .filter(
            GoogleAdsComparisonReport.is_latest == True
        )
        .scalar()
        or 0
    )

    total_reports_generated = (
        competitor_reports
        + instagram_reports
        + google_ads_reports
    )

    # 3. INSTAGRAM ENGAGEMENT  

    # Our company's Instagram engagement
    our_engagement = (
        db.query(
            func.avg(InstagramAnalysis.engagement_rate)
        )
        .filter(
            InstagramAnalysis.is_latest == True,
            InstagramAnalysis.engagement_rate.isnot(None),
        )
        .scalar()
    )

    # Average competitor Instagram engagement
    competitor_average_engagement = (
        db.query(
            func.avg(
                InstagramCompetitorProfile.engagement_rate
            )
        )
        .join(
        Competitor,
        Competitor.id == InstagramCompetitorProfile.competitor_id
        )
        .filter(
            Competitor.is_active == True,
            InstagramCompetitorProfile.is_latest == True,
            InstagramCompetitorProfile.engagement_rate.isnot(None),
        )
        .scalar()
    )

    # 4. ENGAGEMENT DIFFERENCE

    engagement_difference = None

    if (
        our_engagement is not None
        and competitor_average_engagement is not None
    ):
        engagement_difference = (
            float(our_engagement)
            - float(competitor_average_engagement)
        )

  
    # 5. RECOMMENDATION COUNT

    recommendations_count = 0

    # Competitor comparison recommendations
    competitor_comparisons = (
        db.query(CompetitorComparison)
        .filter(
            CompetitorComparison.is_latest == True
        )
        .all()
    )

    for report in competitor_comparisons:
        if isinstance(report.recommendations, list):
            recommendations_count += len(report.recommendations)

    # Instagram comparison recommendations
    instagram_comparisons = (
        db.query(InstagramComparisonReport)
        .filter(
            InstagramComparisonReport.is_latest == True
        )
        .all()
    )

    for report in instagram_comparisons:

        if isinstance(report.recommendations, list):
            recommendations_count += len(report.recommendations)

        if isinstance(report.content_recommendations, list):
            recommendations_count += len(
                report.content_recommendations
            )

    # Google Ads recommendations
    google_ads_comparisons = (
        db.query(GoogleAdsComparisonReport)
        .filter(
            GoogleAdsComparisonReport.is_latest == True
        )
        .all()
    )

    for report in google_ads_comparisons:

        if isinstance(report.recommendations, list):
            recommendations_count += len(
                report.recommendations
            )


    # ==========================================================
    # RESPONSE
    # ==========================================================

    return {
        "total_competitors_tracked": total_competitors,

        "total_reports_generated": total_reports_generated,
        "recommendations_count": recommendations_count,

        "instagram_engagement": {
            "our_engagement_rate": (
                round(float(our_engagement), 2)
                if our_engagement is not None
                else None
            ),

            "competitor_average": (
                round(float(competitor_average_engagement), 2)
                if competitor_average_engagement is not None
                else None
            ),

            "difference": (
                round(float(engagement_difference), 2)
                if engagement_difference is not None
                else None
            ),
        },
    }