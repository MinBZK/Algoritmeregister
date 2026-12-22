from collections import defaultdict
from datetime import datetime

from dateutil.relativedelta import relativedelta

MONTH_YEAR_FORMAT = "%m-%Y"


def create_dict(data):
    """Build the full cumulative monthly history from a list of dated rows.

    Returns one entry per month (``{"date": "m-yyyy", "count": <cumulative>}``)
    spanning from the earliest row up to the current month, with gaps filled so
    every month in between is present. The frontend keeps the period window
    (defaulting to the last 12 months) and slices client-side, so the full
    history must be returned here.
    """
    monthly_counts = defaultdict(int)

    for row in data:
        dt = row.create_dt
        date_id = f"{dt.month}-{dt.year}"
        monthly_counts[date_id] += 1

    # No data → empty chart (nothing to plot).
    if not monthly_counts:
        return []

    # Fill every month from the earliest recorded month up to the current month
    # so the cumulative line has no gaps.
    earliest = min(monthly_counts.keys(), key=lambda x: datetime.strptime(x, MONTH_YEAR_FORMAT))
    cursor = datetime.strptime(earliest, MONTH_YEAR_FORMAT)
    current_date = datetime.now()
    while cursor <= current_date:
        date_id = f"{cursor.month}-{cursor.year}"
        if date_id not in monthly_counts:
            monthly_counts[date_id] = 0
        cursor += relativedelta(months=1)

    sorted_months = sorted(
        monthly_counts.keys(), key=lambda x: datetime.strptime(x, MONTH_YEAR_FORMAT)
    )

    cumulative_count = 0
    for month in sorted_months:
        cumulative_count += monthly_counts[month]
        monthly_counts[month] = cumulative_count

    return [{"date": month, "count": monthly_counts[month]} for month in sorted_months]
