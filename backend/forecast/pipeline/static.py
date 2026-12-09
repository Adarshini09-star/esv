"""Selected static catchment attributes (feature_dictionary.STATIC). Nothing is imputed here.

'Catchment Area' (shapefile-delineated, km2) comes from metadata_indofloods.csv; every other attribute from
catchment_characteristics_indofloods.csv.
"""
import pandas as pd

from ..feature_dictionary import STATIC_SOURCE_COLUMNS

FROM_METADATA = {"catchment_area_km2": "Catchment Area"}


def _gid(s):
    return s.astype(str).str.replace("INDOFLOODS-gauge-", "", regex=False)


def static_table(catchment_csv, metadata_csv) -> pd.DataFrame:
    c = pd.read_csv(catchment_csv); c["gauge_id"] = _gid(c["GaugeID"])
    m = pd.read_csv(metadata_csv); m["gauge_id"] = _gid(m["GaugeID"])
    m = m.drop_duplicates("gauge_id").set_index("gauge_id")
    out = pd.DataFrame({"gauge_id": c["gauge_id"]})
    for name, col in STATIC_SOURCE_COLUMNS.items():
        out[name] = m.loc[out["gauge_id"], col].values if name in FROM_METADATA else c[col].values
    return out
