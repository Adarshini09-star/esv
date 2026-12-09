"""Evaluation utilities shared by both tasks. Pure functions; no data access.

Classification: PR-AUC (primary), ROC-AUC, precision/recall/false-alarm ratio at a fixed threshold, Brier score,
reliability bins. Regression: MAE, RMSE, R2, skill against persistence, and the same restricted to near-warning samples.
A classifier output is a "score" unless calibrated(...) returned True for it on validation data.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score


def _pairs(y, s):
    y = np.asarray(y, dtype=float); s = np.asarray(s, dtype=float)
    ok = np.isfinite(y) & np.isfinite(s)
    return y[ok], s[ok], int((~ok).sum())


def classification_metrics(y_true, score, threshold: float) -> dict:
    y, s, dropped = _pairs(y_true, score)
    if not set(np.unique(y)) <= {0.0, 1.0}:
        raise ValueError("labels must be 0/1")
    pred = s >= threshold
    tp = int(((pred) & (y == 1)).sum()); fp = int(((pred) & (y == 0)).sum()); fn = int((~pred & (y == 1)).sum())
    both = len(np.unique(y)) == 2
    return {
        "n": int(len(y)), "positives": int(y.sum()), "dropped_missing": dropped,
        "pr_auc": float(average_precision_score(y, s)) if both else None,
        "roc_auc": float(roc_auc_score(y, s)) if both else None,
        "threshold": threshold,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "false_alarm_ratio": fp / (tp + fp) if tp + fp else None,     # false alarms / all alarms
        "brier": float(brier_score_loss(y, np.clip(s, 0, 1))) if ((s >= 0) & (s <= 1)).all() else None,
    }


def reliability_bins(y_true, prob, n_bins: int = 10) -> pd.DataFrame:
    y, p, _ = _pairs(y_true, prob)
    edges = np.linspace(0, 1, n_bins + 1)
    idx = np.clip(np.digitize(p, edges[1:-1]), 0, n_bins - 1)
    rows = [{"bin": i, "lower": edges[i], "upper": edges[i + 1], "n": int((idx == i).sum()),
             "mean_predicted": float(p[idx == i].mean()) if (idx == i).any() else None,
             "observed_rate": float(y[idx == i].mean()) if (idx == i).any() else None} for i in range(n_bins)]
    return pd.DataFrame(rows)


def calibrated(y_true, prob, n_bins: int = 10, max_ece: float = 0.05, min_n: int = 500) -> dict:
    """Expected calibration error on held-out data. 'probability' may be shown only if passed is True."""
    y, p, _ = _pairs(y_true, prob)
    rb = reliability_bins(y, p, n_bins)
    ece = float(np.nansum([(r.n / max(len(y), 1)) * abs(r.mean_predicted - r.observed_rate) for r in rb.itertuples() if r.n]))
    return {"ece": ece, "n": int(len(y)), "passed": bool(len(y) >= min_n and ece <= max_ece)}


def regression_metrics(y_true, y_pred, persistence=None, warning_level=None, near_warning_m: float = 1.0) -> dict:
    y, p, dropped = _pairs(y_true, y_pred)
    err = p - y
    out = {"n": int(len(y)), "dropped_missing": dropped,
           "mae": float(np.mean(np.abs(err))) if len(y) else None,
           "rmse": float(np.sqrt(np.mean(err ** 2))) if len(y) else None,
           "r2": float(1 - np.sum(err ** 2) / np.sum((y - y.mean()) ** 2)) if len(y) > 1 and np.var(y) > 0 else None}
    if persistence is not None:
        yy = np.asarray(y_true, float); pp = np.asarray(y_pred, float); bb = np.asarray(persistence, float)
        ok = np.isfinite(yy) & np.isfinite(pp) & np.isfinite(bb)
        mae_m = np.mean(np.abs(pp[ok] - yy[ok])); mae_b = np.mean(np.abs(bb[ok] - yy[ok]))
        out["mae_persistence"] = float(mae_b) if ok.any() else None
        out["skill_vs_persistence"] = float(1 - mae_m / mae_b) if ok.any() and mae_b > 0 else None
    if warning_level is not None:
        yy = np.asarray(y_true, float); ww = np.asarray(warning_level, float)
        near = np.isfinite(yy) & np.isfinite(ww) & (yy >= ww - near_warning_m)
        out["near_warning"] = regression_metrics(yy[near], np.asarray(y_pred, float)[near]) if near.any() else None
    return out
