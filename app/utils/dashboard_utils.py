from decimal import Decimal
from typing import Optional, Dict


def compute_growth_score(
    current: Dict,
    previous: Optional[Dict]
) -> Decimal:
    """
    Calculates a 0-100 growth score from Instagram + Ads metrics.

    current / previous keys expected:
        engagement_rate, followers_count,
        posting_frequency_per_week, active_ads_count
    Any key may be missing or None — handled with neutral defaults.
    """
    previous = previous or {}

    # Engagement rate — direct value, capped at 10%, scaled to 40 pts
    engagement_rate = float(current.get("engagement_rate") or 0)
    engagement_component = round(min(engagement_rate, 10) / 10 * 40, 1)

    # Follower growth % vs previous — scaled to 30 pts, neutral (15) if no prior data
    prev_followers = previous.get("followers_count")
    curr_followers = current.get("followers_count")
    if prev_followers and curr_followers and prev_followers > 0:
        growth_pct = (curr_followers - prev_followers) / prev_followers * 100
        growth_pct = max(min(growth_pct, 20), -20)
        follower_component = round((growth_pct + 20) / 40 * 30, 1)
    else:
        follower_component = 15.0

    # Posting frequency — direct value, capped at 7/week, scaled to 15 pts
    posting_freq = float(current.get("posting_frequency_per_week") or 0)
    posting_component = round(min(posting_freq, 7) / 7 * 15, 1)

    # Ad activity change vs previous — scaled to 15 pts, neutral (7.5) if no prior data
    prev_ads = previous.get("active_ads_count")
    curr_ads = current.get("active_ads_count")
    if prev_ads is not None and curr_ads is not None:
        ad_delta = max(min(curr_ads - prev_ads, 10), -10)
        ads_component = round((ad_delta + 10) / 20 * 15, 1)
    else:
        ads_component = 7.5

    total = round(
        engagement_component + follower_component + posting_component + ads_component,
        1
    )
    return Decimal(str(total))