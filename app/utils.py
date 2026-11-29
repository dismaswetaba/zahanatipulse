from datetime import datetime, timedelta, timezone
 
# Kenya has no daylight saving, so a fixed +03:00 offset is always correct.
EAT = timezone(timedelta(hours=3))
 
 
def kenya_today():
    """Today's date in Kenya. The database server may be on UTC time."""
    return datetime.now(EAT).date()
 
 
def to_json(row):
    """Turn dates and times into text such as 2026-12-01T09:30:00+03:00."""
    return {
        key: value.isoformat() if hasattr(value, "isoformat") else value
        for key, value in row.items()
    }
