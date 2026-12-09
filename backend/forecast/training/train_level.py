"""Train and evaluate the river-level model (next scheduled 08:00 IST Manual reading).

    python -m backend.forecast.pipeline.level_batch --horizon 24 --out data/derived/level_24h.parquet
    python -m backend.forecast.training.train_level select --horizon 24      # train on 1991-2010, choose on 2011-2015
    python -m backend.forecast.training.train_level final  --horizon 24      # refit, open 2016-2020 ONCE, write the model card
    python -m backend.forecast.training.train_level verify --horizon 24      # is a rebuilt table the data the model was trained on?

Fixed before any result was seen
  - Population: valid pairs of targets.scheduled_pairs. The 11 datum-suspect gauges are not fitted on (documented rule,
    splits.py) and are reported separately. Alias gauges 294 and 636 repeat 208 and 562 and are dropped everywhere.
  - Selection: lowest validation MAE among the candidates below. Never touches 2016-2020 (splits.assert_not_test).
  - Gate ("validated"): on validation, the chosen model beats persistence MAE by >= 5 % overall, is no worse than
    persistence on near-warning samples, and beats persistence at half or more of the stations with >= 100 samples.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import platform
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd
import sklearn
import xgboost
from sklearn.ensemble import RandomForestRegressor
from xgboost import XGBRegressor

from .. import level_model as LM
from ..baselines import ClimatologyBaseline
from ..config import ARTIFACTS, CWC_VALIDATED, IPED_PATH, ROOT
from ..evaluation import regression_metrics
from ..pipeline.level_batch import table_content_sha256
from ..pipeline.level_history import add_history, load_subdaily
from ..registry import MODELS_DIR
from ..splits import assert_not_test, temporal_block

SEED = 42
ALIASES = {"294": "208", "636": "562"}          # identical CWC series (docs/forecast/STATION_ALIAS_REVIEW.md)
NEAR_WARNING_M = 1.0
SCREEN = ROOT / "docs" / "forecast" / "datum_screen"


def load(horizon: int, table: pathlib.Path) -> pd.DataFrame:
    d = pd.read_parquet(table)                         # every gauge-day, so the history columns see excluded days too
    d = add_history(d, load_subdaily(CWC_VALIDATED / "hourly_observations.parquet"))
    d = d[d["status"] == "valid"].copy()
    d = d[~d["gauge_id"].isin(ALIASES)]
    cat = pd.read_csv(ARTIFACTS / "station_catalog.csv", dtype={"gauge_id": str}).set_index("gauge_id")
    d["datum_suspect"] = d["gauge_id"].map(cat["datum_suspect"]).fillna(0).astype(int)
    d["station_type"] = d["gauge_id"].map(cat["station_type"])
    d["block"] = temporal_block(d["issue_date"]).values
    d["y"] = d["target_level_m"] - d["level_m"]
    return d.reset_index(drop=True)


def screened_out(d: pd.DataFrame) -> pd.Series:
    """Rows on gauges or days that the datum screening (report only) flags. Used ONLY to report a datum-consistent
    subset of the evaluation, never to choose or fit a model. Flat-line runs are kept: they may be real pools."""
    sh = pd.read_csv(SCREEN / "datum_screen_shifts.csv", dtype={"gauge_id": str})
    sp = pd.read_csv(SCREEN / "datum_screen_spikes.csv", dtype={"gauge_id": str})
    bad_g = set(sh.loc[~sh["metadata_documents_change"].astype(bool), "gauge_id"])
    spike = set(zip(sp["gauge_id"], sp["date"].astype(str)))
    return (d["gauge_id"].isin(bad_g) | (d["datum_suspect"] == 1)
            | pd.Series([(g, i) in spike or (g, t) in spike for g, i, t in zip(d["gauge_id"], d["issue_date"], d["target_date"])], index=d.index))


def block_metrics(d: pd.DataFrame, pred: np.ndarray) -> dict:
    """Metrics of a level prediction against the observed target, with persistence on the same rows."""
    y, base, warn = d["target_level_m"], d["level_m"], d["warning_level_m"]
    m = regression_metrics(y, pred, persistence=base, warning_level=warn, near_warning_m=NEAR_WARNING_M)
    nw = d[(y >= warn - NEAR_WARNING_M)].index
    if len(nw):
        pos = d.index.get_indexer(nw)
        m["near_warning"]["mae_persistence"] = float(np.mean(np.abs(base.iloc[pos] - y.iloc[pos])))
    ch = (y - base).abs()
    for name, mask in (("change_under_0.1m", ch < 0.1), ("change_0.1_to_0.5m", (ch >= 0.1) & (ch < 0.5)), ("change_over_0.5m", ch >= 0.5)):
        i = np.flatnonzero(mask.values)
        if len(i):
            m[name] = {"n": int(len(i)), "mae": float(np.mean(np.abs(pred[i] - y.values[i]))), "mae_persistence": float(ch.values[i].mean())}
    return m


def by_station(d: pd.DataFrame, pred: np.ndarray, min_n: int = 100) -> pd.DataFrame:
    t = pd.DataFrame({"gauge_id": d["gauge_id"], "e": np.abs(pred - d["target_level_m"].values), "p": np.abs(d["level_m"] - d["target_level_m"]).values})
    g = t.groupby("gauge_id").agg(n=("e", "size"), mae=("e", "mean"), mae_persistence=("p", "mean"), abs_error_sum=("e", "sum")).reset_index()
    g["skill"] = 1 - g["mae"] / g["mae_persistence"].where(g["mae_persistence"] > 0)
    g["eligible"] = g["n"] >= min_n
    return g


def baselines(d: pd.DataFrame, train: pd.DataFrame) -> dict:
    clim = ClimatologyBaseline(24).fit(
        pd.DataFrame({"gauge_id": train["gauge_id"], "obs_time": pd.to_datetime(train["issue_date"]).dt.tz_localize("Asia/Kolkata") + pd.Timedelta(hours=8),
                      "level_m": train["level_m"]}), pd.Series("train", index=train.index))
    cp = clim.predict(pd.DataFrame({"gauge_id": d["gauge_id"], "issue_month": pd.to_datetime(d["issue_date"]).dt.month}))
    out = {"persistence": (d["level_m"], np.ones(len(d), bool)), "linear_trend": (d["level_m"] + d["level_change_1d_m"], d["level_change_1d_m"].notna().values),
           "gauge_month_climatology": (cp, cp.notna().values)}
    res = {}
    for k, (p, ok) in out.items():
        m = regression_metrics(d["target_level_m"][ok], np.asarray(p, float)[ok], persistence=d["level_m"][ok])
        res[k] = {x: m[x] for x in ("n", "mae", "rmse", "r2", "skill_vs_persistence") if x in m}
        res[k]["coverage"] = float(ok.mean())
    return res


def candidates():
    """Round 2 (4 December 2026). Round 1 (feature sets dynamic, dynamic_static; selection_round1.json) failed the gate on
    near-warning samples; the gate is unchanged. Added: recent-behaviour inputs and a loss between absolute and squared."""
    for fs in ("history_static", "recent_static"):
        for depth, obj in ((6, "reg:absoluteerror"), (6, "reg:squarederror"), (6, "reg:pseudohubererror")):
            yield {"kind": "xgboost", "features": fs, "params": dict(max_depth=depth, objective=obj, learning_rate=0.05, n_estimators=1500, min_child_weight=20,
                                                                    subsample=0.8, colsample_bytree=0.8, tree_method="hist", random_state=SEED, n_jobs=6)}
        yield {"kind": "random_forest", "features": fs, "params": dict(n_estimators=150, min_samples_leaf=20, max_features=0.5, max_samples=0.5,
                                                                      random_state=SEED, n_jobs=6)}


def fit(c: dict, X, y, Xv=None, yv=None, n_estimators=None):
    p = dict(c["params"])
    if c["kind"] == "random_forest":
        return RandomForestRegressor(**p).fit(X, y)
    if n_estimators:                                   # refit at the size chosen on validation
        return XGBRegressor(**{**p, "n_estimators": n_estimators}).fit(X, y)
    m = XGBRegressor(**p, early_stopping_rounds=50, eval_metric="mae")
    return m.fit(X, y, eval_set=[(Xv, yv)], verbose=False)


def select(horizon: int, table: pathlib.Path):
    d = load(horizon, table)
    d = d[d["block"] != "test"]                        # the test block is not even held in memory past this line
    tr = d[(d["block"] == "train") & (d["datum_suspect"] == 0)]
    va = d[(d["block"] == "validation") & (d["datum_suspect"] == 0)]
    assert_not_test(d["block"])
    res = {"horizon_h": horizon, "n_train": len(tr), "train_stations": int(tr["gauge_id"].nunique()), "n_validation": len(va),
           "validation_stations": int(va["gauge_id"].nunique()), "baselines": baselines(va, tr), "candidates": []}
    for c in candidates():
        feats = LM.FEATURE_SETS[c["features"]]
        X, Xv = LM.design_matrix(tr, feats), LM.design_matrix(va, feats)
        m = fit(c, X, tr["y"], Xv, va["y"])
        p = va["level_m"].values + m.predict(Xv)
        bm = block_metrics(va, p); st = by_station(va, p)
        e = st[st["eligible"]]
        row = {**c, "best_iteration": int(m.best_iteration) + 1 if c["kind"] == "xgboost" else None, "validation": bm,
               "stations_eligible": int(len(e)), "stations_better_than_persistence": int((e["skill"] > 0).sum())}
        res["candidates"].append(row)
        print(c["kind"], c["features"], c["params"].get("max_depth"), c["params"].get("objective"), "MAE", round(bm["mae"], 4),
              "persistence", round(bm["mae_persistence"], 4), "skill", round(bm["skill_vs_persistence"], 4), "near", round(bm["near_warning"]["mae"], 4), flush=True)
    best = min(res["candidates"], key=lambda r: r["validation"]["mae"])
    v = best["validation"]
    res["gate"] = {"skill_at_least_0.05": v["skill_vs_persistence"] >= 0.05, "near_warning_no_worse": v["near_warning"]["mae"] <= v["near_warning"]["mae_persistence"],
                   "half_of_stations_better": best["stations_better_than_persistence"] * 2 >= best["stations_eligible"]}
    res["chosen"] = {k: best[k] for k in ("kind", "features", "params", "best_iteration")}
    res["passed"] = all(res["gate"].values())
    out = MODELS_DIR / f"level_{horizon}h"; out.mkdir(parents=True, exist_ok=True)
    (out / "selection.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    print("BEST", res["chosen"], "gate", res["gate"], "passed", res["passed"])


def final(horizon: int, table: pathlib.Path, version: str):
    out = MODELS_DIR / f"level_{horizon}h"
    if (out / "model_card.json").exists():
        raise SystemExit(f"{out/'model_card.json'} exists. The test block is opened once per model version: bump --version and move the old card first.")
    sel = json.loads((out / "selection.json").read_text(encoding="utf-8"))
    d = load(horizon, table)
    feats = LM.FEATURE_SETS[sel["chosen"]["features"]]
    fitd = d[d["block"].isin(["train", "validation"]) & (d["datum_suspect"] == 0)]
    m = fit(sel["chosen"], LM.design_matrix(fitd, feats), fitd["y"], n_estimators=sel["chosen"]["best_iteration"])
    name = "model.json" if sel["chosen"]["kind"] == "xgboost" else "model.joblib"
    (m.save_model if name == "model.json" else lambda p: joblib.dump(m, p, compress=3))(out / name)
    te = d[(d["block"] == "test")].reset_index(drop=True)
    pred = te["level_m"].values + m.predict(LM.design_matrix(te, feats))
    prim = te["datum_suspect"] == 0
    flagged = screened_out(te)
    sub = lambda mask: block_metrics(te[mask].reset_index(drop=True), pred[mask.values])
    st = by_station(te[prim].reset_index(drop=True), pred[prim.values]); e = st[st["eligible"]]
    cont = st.sort_values("abs_error_sum", ascending=False)
    err = pred[prim.values] - te.loc[prim, "target_level_m"].values
    test = {"primary": sub(prim), "datum_consistent": sub(~flagged), "datum_suspect_gauges": sub(~prim) if (~prim).any() else None,
            "by_station_type": {t: sub(prim & (te["station_type"] == t)) for t in sorted(te["station_type"].dropna().unique())},
            "unseen_stations": sub(prim & ~te["gauge_id"].isin(set(fitd["gauge_id"]))),
            "seen_stations": sub(prim & te["gauge_id"].isin(set(fitd["gauge_id"]))),
            "stations": {"count": int(len(st)), "eligible_100_samples": int(len(e)), "better_than_persistence": int((e["skill"] > 0).sum()),
                         "median_skill": float(e["skill"].median()), "top5_share_of_abs_error": float(cont["abs_error_sum"].head(5).sum() / cont["abs_error_sum"].sum()),
                         "top5_gauges": cont["gauge_id"].head(5).tolist()},
            "residuals": {"mean": float(err.mean()), "median": float(np.median(err)), "p05": float(np.quantile(err, .05)), "p95": float(np.quantile(err, .95)), "p99_abs": float(np.quantile(np.abs(err), .99))},
            "baselines": baselines(te[prim].reset_index(drop=True), d[(d["block"] == "train") & (d["datum_suspect"] == 0)])}
    imp = (pd.Series(m.feature_importances_, index=feats).sort_values(ascending=False)).round(4).to_dict()
    best = min(sel["candidates"], key=lambda r: r["validation"]["mae"])
    card = {"task": "level", "horizon_h": horizon, "model_version": version, "kind": sel["chosen"]["kind"], "artifact": name,
            "artifact_sha256": LM.sha256(out / name), "features": feats, "feature_set": sel["chosen"]["features"],
            "prediction": "level at 08:00 on D + predicted change", "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "fitted_on_blocks": ["train", "validation"], "fitted_rows": int(len(fitd)), "fitted_stations": int(fitd["gauge_id"].nunique()),
            "config": sel["chosen"], "seed": SEED,
            "environment": {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__, "scikit_learn": sklearn.__version__, "xgboost": xgboost.__version__},
            "dataset": {"table_sha256": LM.sha256(table), "table_content_sha256": table_content_sha256(table), "observations_sha256": LM.sha256(CWC_VALIDATED / "observations.parquet"), "iped_sha256": LM.sha256(IPED_PATH),
                        "split": "train 1991-2010, validation 2011-2015, test 2016-2020, 30-day gaps"},
            "authorisation": "Trained on the project owner's instruction of 4 December 2026. A project-guide sign-off of the readiness review has not been recorded.",
            "validation": {"passed": bool(sel["passed"]), "gate": sel["gate"], "block": "2011-2015, fitted on 1991-2010 only",
                           "metrics": {k: best["validation"][k] for k in ("n", "mae", "rmse", "r2", "mae_persistence", "skill_vs_persistence")}},
            "test": test, "feature_importance": imp}
    (out / "model_card.json").write_text(json.dumps(card, indent=2), encoding="utf-8")
    st.sort_values("gauge_id").to_csv(out / "test_by_station.csv", index=False)
    print(json.dumps({k: card[k] for k in ("kind", "validation", "test")}, indent=1)[:6000])


def verify(horizon: int, table: pathlib.Path) -> bool:
    """Is `table` the data this model was trained on? Compares content (build time ignored), not file bytes."""
    card = json.loads((MODELS_DIR / f"level_{horizon}h" / "model_card.json").read_text(encoding="utf-8"))
    want = card["dataset"].get("table_content_sha256")
    if not want:
        print(f"{card['model_version']}: the model card records no content checksum; only the file checksum, which changes with every rebuild.")
        return False
    got = table_content_sha256(table)
    print(f"{card['model_version']}: {'MATCH' if got == want else 'DIFFERENT'} (table {got[:16]}..., card {want[:16]}...)")
    return got == want


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["select", "final", "verify"]); ap.add_argument("--horizon", type=int, default=24)
    ap.add_argument("--table", type=pathlib.Path); ap.add_argument("--version", default="level_24h_v1")
    a = ap.parse_args()
    tab = a.table or ROOT / "data" / "derived" / f"level_{a.horizon}h.parquet"
    if a.stage == "verify":
        raise SystemExit(0 if verify(a.horizon, tab) else 1)
    select(a.horizon, tab) if a.stage == "select" else final(a.horizon, tab, a.version)
