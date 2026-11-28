def to_json(row):
    """Turn dates and times into text such as 2026-12-01T09:30:00+03:00."""
    return {
        key: value.isoformat() if hasattr(value, "isoformat") else value
        for key, value in row.items()
    }
