"""Calendar features from the issue date only."""
import numpy as np
import pandas as pd


def calendar_features(issue_date: pd.Series) -> pd.DataFrame:
    d = pd.to_datetime(issue_date)
    m = d.dt.month
    return pd.DataFrame({
        "issue_month": m.astype(int),
        "month_sin": np.sin(2 * np.pi * (m - 1) / 12),
        "month_cos": np.cos(2 * np.pi * (m - 1) / 12),
        "is_monsoon": m.between(6, 9).astype(int),
        "issue_year": d.dt.year.astype(int),
    }, index=issue_date.index)
