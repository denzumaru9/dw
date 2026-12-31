"""Read-only descriptive statistics for supplied historical price observations."""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping


def analyze_historical_prices(
    rows: Iterable[Mapping], *, close_key: str = "close", window: int = 5,
) -> dict:
    """Summarize a caller-supplied series; no market access or trading signal."""
    if not isinstance(close_key, str) or not close_key or len(close_key) > 64:
        raise ValueError("close_key must be a non-empty short string")
    if isinstance(window, bool) or not isinstance(window, int) or not 2 <= window <= 10000:
        raise ValueError("window must be an integer between 2 and 10000")
    closes = []
    for row in rows:
        if not isinstance(row, Mapping) or close_key not in row:
            raise ValueError("each observation must contain the close field")
        try:
            value = float(row[close_key])
        except (TypeError, ValueError) as exc:
            raise ValueError("close observations must be finite positive numbers") from exc
        if not math.isfinite(value) or value <= 0:
            raise ValueError("close observations must be finite positive numbers")
        closes.append(value)
    if len(closes) < window:
        raise ValueError(f"at least {window} observations are required")
    returns = [current / previous - 1.0 for previous, current in zip(closes, closes[1:])]
    mean = sum(returns) / len(returns)
    variance = sum((item - mean) ** 2 for item in returns) / len(returns)
    return {
        "observations": len(closes),
        "latest_close": closes[-1],
        "simple_moving_average": sum(closes[-window:]) / window,
        "mean_period_return_pct": mean * 100.0,
        "period_return_volatility_pct": math.sqrt(variance) * 100.0,
        "mode": "historical descriptive statistics only",
        "trading": False,
        "investment_advice": False,
    }
