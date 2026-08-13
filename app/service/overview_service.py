from datetime import datetime, timezone, timedelta

from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models.competitor_model import Competitor
from app.models.competetor_analyser import (
    CompetitorComparison,
)
from app.models.instagram_comparison_report import (
    InstagramComparisonReport,
)
from app.models.google_ads_comparison_report import (
    GoogleAdsComparisonReport,
)


def get_overview_data(db: Session):

    now = datetime.now(timezone.utc)

    # ==========================================================
    # 1. COMPETITORS TRACKED
    # ==========================================================

    total_competitors = (
        db.query(func.count(Competitor.id))
        .filter(Competitor.is_active == True)
        .scalar()
        or 0
    )

    # First day of current month
    month_start = now.replace(
        day=1,
        hour=0,
        minute=0,
        second=0,
        microsecond=0,
    )

    competitors_this_month = (
        db.query(func.count(Competitor.id))
        .filter(
            Competitor.is_active == True,
            Competitor.created_at >= month_start,
        )
        .scalar()
        or 0
    )

    # ==========================================================
    # 2. ALERTS
    # ==========================================================
    #
    # We currently do NOT have a dedicated alerts/activity table.
    # Therefore we don't fake this number.
    #

    alerts_data = {
        "value": None,
        "trend": None,
        "available": False,
    }

    # ==========================================================
    # 3. COMPETITOR GROWTH
    # ==========================================================
    #
    # Historical competitor metrics are not currently stored.
    # Therefore real growth cannot be calculated yet.
    #

    growth_data = {
        "value": None,
        "trend": None,
        "available": False,
    }

    # ==========================================================
    # 4. NEW OPPORTUNITIES
    # ==========================================================
    #
    # For now, an opportunity means a recommendation generated
    # by a recent/latest comparison report.
    #

    week_start = now - timedelta(days=7)

    opportunity_count = 0
    high_priority_count = 0

    # ----------------------------------------------------------
    # Competitor comparison recommendations
    # ----------------------------------------------------------

    competitor_reports = (
        db.query(CompetitorComparison)
        .filter(
            CompetitorComparison.is_latest == True,
            CompetitorComparison.created_at >= week_start,
        )
        .all()
    )

    for report in competitor_reports:

        recommendations = report.recommendations or []

        if isinstance(recommendations, list):

            opportunity_count += len(recommendations)

            for recommendation in recommendations:

                if isinstance(recommendation, dict):

                    priority = str(
                        recommendation.get("priority", "")
                    ).lower()

                    if priority in {"high", "critical"}:
                        high_priority_count += 1

    # ----------------------------------------------------------
    # Instagram comparison recommendations
    # ----------------------------------------------------------

    instagram_reports = (
        db.query(InstagramComparisonReport)
        .filter(
            InstagramComparisonReport.is_latest == True,
            InstagramComparisonReport.created_at >= week_start,
        )
        .all()
    )

    for report in instagram_reports:

        recommendations = report.recommendations or []

        if isinstance(recommendations, list):

            opportunity_count += len(recommendations)

            for recommendation in recommendations:

                if isinstance(recommendation, dict):

                    priority = str(
                        recommendation.get("priority", "")
                    ).lower()

                    if priority in {"high", "critical"}:
                        high_priority_count += 1

        content_recommendations = (
            report.content_recommendations or []
        )

        if isinstance(content_recommendations, list):

            opportunity_count += len(content_recommendations)

            for recommendation in content_recommendations:

                if isinstance(recommendation, dict):

                    priority = str(
                        recommendation.get("priority", "")
                    ).lower()

                    if priority in {"high", "critical"}:
                        high_priority_count += 1

    # ----------------------------------------------------------
    # Google Ads recommendations
    # ----------------------------------------------------------

    google_ads_reports = (
        db.query(GoogleAdsComparisonReport)
        .filter(
            GoogleAdsComparisonReport.is_latest == True,
            GoogleAdsComparisonReport.created_at >= week_start,
        )
        .all()
    )

    for report in google_ads_reports:

        recommendations = report.recommendations or []

        if isinstance(recommendations, list):

            opportunity_count += len(recommendations)

            for recommendation in recommendations:

                if isinstance(recommendation, dict):

                    priority = str(
                        recommendation.get("priority", "")
                    ).lower()

                    if priority in {"high", "critical"}:
                        high_priority_count += 1

    return {
        "competitors_tracked": {
            "value": total_competitors,
            "trend": f"+{competitors_this_month} this month",
            "available": True,
        },

        "alerts_this_week": alerts_data,

        "competitor_growth": growth_data,

        "new_opportunities": {
            "value": opportunity_count,
            "trend": f"{high_priority_count} high-priority",
            "available": True,
        },
    }