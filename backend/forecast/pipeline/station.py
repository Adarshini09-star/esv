"""Station features from the app's station table (backend/research/data/stations.csv)."""
import pandas as pd

REGULATED = {"reservoir", "barrage", "dam"}


def station_table(stations_csv) -> pd.DataFrame:
    s = pd.read_csv(stations_csv, dtype={"gauge_id": str})
    return pd.DataFrame({
        "gauge_id": s["gauge_id"],
        "latitude": s["latitude"], "longitude": s["longitude"],
        "station_type": s["station_type"],
        "is_regulated": s["station_type"].isin(REGULATED).astype(int),
        "stage_only": (s["streamflow_entries"].fillna(0) == 0).astype(int),
        "warning_level_m": s["warning_m"], "danger_level_m": s["danger_m"],
    })
