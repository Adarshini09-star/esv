"""Final data-quality review (2 December 2026):
  1. occurrence training readiness needs both classes, with coverage, and never counts unknown or fixtures;
  2. missing observation records can never become negative labels (eight cases);
  3. observation availability is kept separate from task-specific training readiness, in the API and the page.

Every reading below is a TEST FIXTURE built in memory (imaginary levels for invented gauges or gauge 739); none is an
observation and nothing is written to data/cwc/. Where readiness.assess is called with test_fixture=False, it is to test
the counting logic on in-memory fixtures; the validator itself always marks fixtures and they are always blocked.
"""
import json
import pathlib
import random
import sys

import pandas as pd
import pytest
from fastapi.testclient import TestClient

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backend.forecast import observations, readiness, registry, service                  # noqa: E402
from backend.forecast.cwc import eligibility as EL                                       # noqa: E402
from backend.forecast.cwc.validate import publish, validate                              # noqa: E402
from backend.forecast.labels import occurrence_label, training_label                     # noqa: E402
from backend.forecast.pipeline.levels import level_features                              # noqa: E402
import backend.main as main                                                              # noqa: E402

client = TestClient(main.app)
TASK_KEYS = ["occurrence_24h", "occurrence_48h", "level_24h", "level_48h"]


# ================================================================ fixture builders (TEST FIXTURE values only)
def reading(g, day, lv, q, hhmm="08:00"):
    return {"gauge_id": g, "cwc_station_code": f"TEST-{g}", "obs_time": f"{day}T{hhmm}:00+05:30", "obs_date": day,
            "level_m": "" if lv is None else lv, "reading_type": "single_reading", "quality": q, "quality_source": "", "remark": ""}


def avail(g, day, exp, rec, reason=""):
    return {"gauge_id": g, "date": day, "readings_expected": exp, "readings_received": rec, "missing_reason": reason}


def thresholds(gauges, warning=10.0):
    return pd.DataFrame([{"gauge_id": g, "cwc_station_code": f"TEST-{g}", "warning_level_m": warning, "danger_level_m": warning + 1,
                          "highest_flood_level_m": "", "datum": "test datum", "effective_from": "1980-01-01", "effective_to": "",
                          "remark": ""} for g in gauges])


def stations(gauges, datum_changes="none known"):
    return pd.DataFrame([{"gauge_id": g, "cwc_station_code": f"TEST-{g}", "station_name": f"Test {g}", "river": "test",
                          "latitude": 21.2111, "longitude": 86.1206, "datum": "test datum", "datum_changes": datum_changes,
                          "station_type": "river"} for g in gauges])


def days(start, n):
    return [d.strftime("%Y-%m-%d") for d in pd.date_range(start, periods=n, freq="D")]


def build(obs, av, gauges=("739",), th=None, st=None):
    ob = pd.DataFrame(obs); a = pd.DataFrame(av)
    th = thresholds(gauges) if th is None else th
    st = stations(gauges) if st is None else st
    return ob, EL.build(ob, a, th, st), th


def write_delivery(tmp, ob, av, gauges=("739",)):
    r = tmp / "received"; r.mkdir(parents=True, exist_ok=True)
    json.dump({"source": "TEST FIXTURE for unit tests", "licence": "none: test fixture", "provided_to": "-", "delivered_on": "2026-12-01",
               "period": "test", "contact": "-", "notes": "not observations"}, open(r / "delivery.json", "w"))
    stations(gauges).to_csv(r / "stations.csv", index=False)
    pd.DataFrame(ob).to_csv(r / "observations.csv", index=False)
    pd.DataFrame(av).to_csv(r / "availability.csv", index=False)
    thresholds(gauges, 37.44).to_csv(r / "thresholds.csv", index=False)
    return r


def issue(day):
    return f"{day}T08:00:00+05:30"


def assert_never_negative(ob, el, th, g, d, h=24):
    """Unknown cannot become negative: the label is unknown, training_label refuses it, readiness does not count it."""
    lab = occurrence_label(ob, el, th, g, issue(d), h)
    assert lab.status == "unknown" and lab.label is None, (lab.status, lab.reasons)
    with pytest.raises(ValueError, match="never negative"):
        training_label(lab)
    s = readiness.assess_samples(ob, el, h).set_index(["gauge_id", "issue_date"])
    if (g, d) in s.index:
        assert s.loc[(g, d), "occurrence"] == "unknown"
    return lab


D = days("2005-08-01", 4)          # issue day D[1]: a 24 h window touches D[1] and D[2]


def clean_base(g="739", lv=9.0):
    obs = [reading(g, d, lv, "good") for d in D]
    av = [avail(g, d, 1, 1) for d in D]
    return obs, av


# ================================================================ 2. missing records never become negative
def test_case_complete_day_all_good_is_negative_and_counted():
    ob, el, th = build(*clean_base())
    e = el.set_index("date")
    assert e.loc[D[1], "coverage_status"] == "complete" and e.loc[D[1], "eligible_negative"]
    lab = occurrence_label(ob, el, th, "739", issue(D[1]), 24)
    assert lab.status == "negative" and training_label(lab) == 0
    s = readiness.assess_samples(ob, el, 24).set_index(["gauge_id", "issue_date"])
    assert s.loc[("739", D[1]), "occurrence"] == "negative"


def test_case_missing_placeholder_with_availability_row():
    obs, av = clean_base()
    obs[2] = reading("739", D[2], None, "missing")                           # expected, not observed, placeholder sent
    av[2] = avail("739", D[2], 1, 0, "instrument fault")                     # received counts observed readings: 0
    ob, el, th = build(obs, av)
    r = el.set_index("date").loc[D[2]]
    assert r["readings_present"] == 0 and r["n_missing_rows"] == 1 and r["count_check"] == "consistent"
    assert r["coverage_status"] == "none" and not r["eligible_negative"]               # nothing observed that day
    assert "missing placeholder row" in r["exclusion_reasons"]
    assert_never_negative(ob, el, th, "739", D[1])


def test_case_missing_placeholder_counted_as_received_is_quarantined(tmp_path):
    obs, av = clean_base()
    obs[2] = reading("739", D[2], None, "missing")
    av[2] = avail("739", D[2], 1, 1)                                          # wrong: the placeholder was counted
    ob, el, th = build(obs, av)
    r = el.set_index("date").loc[D[2]]
    assert r["count_check"] == "placeholder_counted" and r["coverage_status"] == "quarantined_count_mismatch"
    assert not r["eligible_negative"] and not r["eligible_positive_evidence"]
    assert_never_negative(ob, el, th, "739", D[1])
    rep, _ = validate(write_delivery(tmp_path, [dict(o, level_m=(36.0 if o["level_m"] != "" else "")) for o in obs], av),
                      allow_test_fixture=True)
    assert any("count 'missing' placeholder rows as received" in w for w in rep.warnings), rep.warnings


def test_placeholder_with_a_value_is_never_counted_as_observed(tmp_path):
    obs, av = clean_base()
    obs[2] = reading("739", D[2], 9.0, "missing")                            # malformed: marked missing but carries a level
    ob, el, th = build(obs, av)
    r = el.set_index("date").loc[D[2]]
    assert r["readings_present"] == 0 and r["count_check"] != "consistent" and not r["eligible_negative"]
    assert_never_negative(ob, el, th, "739", D[1])
    rep, _ = validate(write_delivery(tmp_path, obs, av), allow_test_fixture=True)
    assert any("marked missing but carrying a level" in e for e in rep.errors)


def test_case_missing_observation_with_no_placeholder_row():
    obs, av = clean_base()
    del obs[2]                                                                # no row at all for D[2]
    av[2] = avail("739", D[2], 1, 0)
    ob, el, th = build(obs, av)
    r = el.set_index("date").loc[D[2]]
    assert r["coverage_status"] == "none" and r["missing_reason"] == "not given" and not r["eligible_negative"]
    assert_never_negative(ob, el, th, "739", D[1])


def test_case_partial_coverage():
    obs, av = clean_base()
    obs += [reading("739", D[2], 9.1, "good", "14:00")]
    av[2] = avail("739", D[2], 3, 2)                                          # 3 expected, 2 observed
    ob, el, th = build(obs, av)
    r = el.set_index("date").loc[D[2]]
    assert r["coverage_status"] == "partial" and "2 of 3 expected readings observed" in r["exclusion_reasons"]
    assert_never_negative(ob, el, th, "739", D[1])


def test_case_suspect_reading():
    obs, av = clean_base()
    obs[2] = reading("739", D[2], 9.0, "suspect")
    ob, el, th = build(obs, av)
    r = el.set_index("date").loc[D[2]]
    assert r["coverage_status"] == "complete" and "suspect reading" in r["exclusion_reasons"] and not r["eligible_negative"]
    assert_never_negative(ob, el, th, "739", D[1])


def test_case_estimated_reading():
    obs, av = clean_base()
    obs[2] = reading("739", D[2], 9.0, "estimated")
    ob, el, th = build(obs, av)
    assert not el.set_index("date").loc[D[2], "eligible_negative"]
    assert_never_negative(ob, el, th, "739", D[1])                            # primary policy
    sep = occurrence_label(ob, el, th, "739", issue(D[1]), 24, policy="including_estimated")
    assert sep.status == "negative" and sep.uses_estimated is True and sep.policy == "including_estimated"


def test_case_count_mismatch():
    obs, av = clean_base()
    av[2] = avail("739", D[2], 1, 0)                                          # declares 0, but a reading is present
    ob, el, th = build(obs, av)
    r = el.set_index("date").loc[D[2]]
    assert r["count_check"] == "mismatch" and r["coverage_status"] == "quarantined_count_mismatch"
    assert_never_negative(ob, el, th, "739", D[1])


def test_case_rows_exceed_expected():
    obs, av = clean_base()
    obs += [reading("739", D[2], None, "missing", "14:00")]                   # 1 expected, 1 observed + 1 placeholder
    ob, el, th = build(obs, av)
    assert el.set_index("date").loc[D[2], "count_check"] == "rows_exceed_expected"
    assert_never_negative(ob, el, th, "739", D[1])


def test_case_missing_availability_record(tmp_path):
    obs, av = clean_base()
    del av[2]                                                                 # readings on D[2] but no availability row
    ob, el, th = build(obs, av)
    r = el.set_index("date").loc[D[2]]
    assert r["coverage_status"] == "no_availability_row" and not r["eligible_negative"] and not r["eligible_positive_evidence"]
    assert_never_negative(ob, el, th, "739", D[1])
    el2 = el[el["date"] != D[2]]                                              # the day absent from the table altogether
    lab = assert_never_negative(ob, el2, th, "739", D[1])
    assert any("no gauge-day in the eligibility table" in w for w in lab.reasons)
    rep, _ = validate(write_delivery(tmp_path, [dict(o, level_m=36.0) for o in obs], av), allow_test_fixture=True)
    assert not rep.passed and any("no availability row" in e for e in rep.errors)


def test_vectorised_and_row_negative_rules_agree():
    rng = random.Random(7)
    rows = []
    for i in range(400):
        exp = rng.choice([0, 1, 3, float("nan")])
        rows.append({"coverage_status": rng.choice(["complete", "partial", "none", "quarantined_count_mismatch", "no_availability_row"]),
                     "count_check": rng.choice(["consistent", "mismatch", "placeholder_counted", "rows_exceed_expected"]),
                     "n_missing_rows": rng.choice([0, 0, 1]), "readings_expected": exp, "readings_present": rng.choice([0, 1, 2, 3]),
                     "n_good": rng.choice([0, 1, 2, 3]), "n_estimated": rng.choice([0, 0, 1]), "n_suspect": rng.choice([0, 0, 1]),
                     "threshold_status": rng.choice(["ok", "ok", "missing", "ambiguous"]), "datum_status": rng.choice(["ok", "ok", "unresolved"])})
    e = pd.DataFrame(rows)
    for policy in ("primary", "including_estimated"):
        mask, why = EL.negative_day_frame(e, policy)
        for i, r in e.iterrows():
            rr = EL.negative_day_reasons(r, policy)
            assert mask[i] == (not rr) and why[i] == "; ".join(rr), (i, policy, rr, why[i])


# ================================================================ equivalence of readiness counts with the label rules
def random_delivery(seed, gauges=("G1", "G2"), n_days=16):
    rng = random.Random(seed)
    obs, av = [], []
    for g in gauges:
        for d in days("2005-07-01", n_days):
            exp = rng.choice([1, 1, 3])
            slots = ["08:00"] if exp == 1 else ["02:00", "08:00", "20:00"]
            n_obs = n_ph = 0
            for hh in slots:
                k = rng.random()
                if k < 0.70:
                    obs.append(reading(g, d, round(rng.uniform(9.0, 11.0), 2), "good", hh)); n_obs += 1
                elif k < 0.76:
                    obs.append(reading(g, d, round(rng.uniform(9.0, 11.0), 2), "estimated", hh)); n_obs += 1
                elif k < 0.82:
                    obs.append(reading(g, d, round(rng.uniform(9.0, 11.0), 2), "suspect", hh)); n_obs += 1
                elif k < 0.88:
                    obs.append(reading(g, d, None, "missing", hh)); n_ph += 1
            k = rng.random()
            if k < 0.05:
                continue                                                       # no availability row
            rec = n_obs if k < 0.85 else (n_obs + n_ph if k < 0.92 else max(0, n_obs - 1))
            av.append(avail(g, d, exp, min(rec, exp)))
    th = pd.DataFrame([{"gauge_id": "G1", "warning_level_m": 10.0, "effective_from": "1980-01-01", "effective_to": "2005-07-08"},
                       {"gauge_id": "G1", "warning_level_m": 10.4, "effective_from": "2005-07-09", "effective_to": ""},
                       {"gauge_id": "G2", "warning_level_m": 10.2, "effective_from": "2005-07-03", "effective_to": ""}])
    st = stations(gauges)
    if seed % 3 == 0:
        st.loc[st["gauge_id"] == "G2", "datum_changes"] = "1998 datum shift"
    ob = pd.DataFrame(obs)
    return ob, EL.build(ob, pd.DataFrame(av), th, st), th


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("h", [24, 48])
@pytest.mark.parametrize("policy", ["primary", "including_estimated"])
def test_readiness_counts_match_the_occurrence_label_rules_sample_by_sample(seed, h, policy):
    ob, el, th = random_delivery(seed)
    s = readiness.assess_samples(ob, el, h, policy).set_index(["gauge_id", "issue_date"])
    seen = {"positive": 0, "negative": 0, "unknown": 0}
    for g in ("G1", "G2"):
        for d in days("2005-06-29", 20):
            lab = occurrence_label(ob, el, th, g, issue(d), h, policy)
            row = s.loc[(g, d)] if (g, d) in s.index else None
            assert (row["occurrence"] if row is not None else "unknown") == lab.status, (g, d, lab.reasons)
            if row is not None:
                lf = level_features(ob, g, pd.Timestamp(issue(d)), th, policy)
                assert bool(row["has_current_level"]) == (lf["level_m"] == lf["level_m"]), (g, d)
            seen[lab.status] += 1
    assert seen["unknown"] > 0                                                # the fixtures do exercise unknown


# ================================================================ 1. occurrence readiness needs both classes
YEARS = {"train": ["2000", "2005"], "validation": ["2012"], "test": ["2018"]}


def season(g, year, peak=None, n=8, below=9.5, above=10.6):
    """n clean days in August; `peak` = index of a day above warning (10.0) or None."""
    ds = days(f"{year}-08-01", n)
    return ([reading(g, d, above if i == peak else below, "good") for i, d in enumerate(ds)], [avail(g, d, 1, 1) for d in ds])


def multi(spec, gauges=("A1", "B1")):
    obs, av = [], []
    for g in gauges:
        for year, peak in spec:
            o, a = season(g, year, peak); obs += o; av += a
    ob = pd.DataFrame(obs)
    return ob, EL.build(ob, pd.DataFrame(av), thresholds(gauges), stations(gauges))


GROUPS = {"A1": "stationA", "B1": "stationB"}
WARN = {"A1": 10.0, "B1": 10.0}


def iped_fixture(gauges=("A1", "B1"), years=("2000", "2005", "2012", "2018")):
    """TEST FIXTURE rainfall (1 mm every day) so that rainfall availability is not the limiting factor."""
    days_ = pd.concat([pd.Series(pd.date_range(f"{y}-07-01", f"{y}-09-30")) for y in years])
    return pd.DataFrame([(g, d, 1.0) for g in gauges for d in days_], columns=["gauge_id", "date", "pcp_mean_mm"])


def assess(ob, el, fixture=False, groups=GROUPS, iped="default"):
    return readiness.assess(ob, el, validated_real=True, test_fixture=fixture, groups=groups,
                            iped=iped_fixture() if iped == "default" else iped, warnings=WARN)
FULL = [("2000", 3), ("2005", 4), ("2012", 3), ("2018", 3)]


def test_both_classes_and_coverage_met_only_pending_review_never_approved():
    ob, el = multi(FULL)
    r = assess(ob, el)
    assert list(r) == ["occurrence_24h", "level_24h", "occurrence_48h", "level_48h"]
    occ = r["occurrence_24h"]
    assert occ["status"] == "requirements_met_pending_review" and occ["training_approved"] is False and occ["blockers"] == []
    c = occ["counts"]
    assert c["positive"] > 0 and c["negative"] > 0 and c["unknown"] > 0
    assert occ["coverage"]["positive"]["stations"] == 2 and occ["coverage"]["positive"]["independent_episodes"] == 8
    assert occ["coverage"]["train"]["positive_episodes"] == 4
    for b in ("train", "validation", "test"):
        assert occ["by_block"][b]["positive"] > 0 and occ["by_block"][b]["negative"] > 0
    assert r["level_24h"]["status"] == "requirements_met_pending_review"
    assert all(v["requirements"] and all("justification" in q for q in v["requirements"]) for v in r.values())


def test_no_positives_blocks_occurrence_but_not_necessarily_regression():
    ob, el = multi([(y, None) for y, _ in FULL])
    r = assess(ob, el)
    occ = r["occurrence_24h"]
    assert occ["status"] == "blocked" and occ["counts"]["positive"] == 0 and occ["counts"]["negative"] > 0
    assert "At least one eligible positive example" in occ["blockers"]
    assert r["level_24h"]["status"] == "requirements_met_pending_review"         # targets exist although no class 1 does


def test_no_negatives_blocks_occurrence():
    obs, av = [], []
    for g in ("A1", "B1"):
        for y in ("2000", "2005", "2012", "2018"):
            ds = days(f"{y}-08-01", 4)
            obs += [reading(g, d, 10.6, "good") for d in ds]; av += [avail(g, d, 1, 1) for d in ds]
    ob = pd.DataFrame(obs); el = EL.build(ob, pd.DataFrame(av), thresholds(("A1", "B1")), stations(("A1", "B1")))
    occ = assess(ob, el)["occurrence_24h"]
    assert occ["status"] == "blocked" and occ["counts"]["negative"] == 0 and "At least one eligible negative example" in occ["blockers"]


def test_0800_only_series_meets_regression_but_never_gives_negatives():
    """A dataset can satisfy one task and not the other. With only the scheduled 08:00 reading and 24 hourly readings
    required for completeness (the TerraSense rule for the NWDP delivery), every day is partial: no negative label can
    exist, so occurrence is blocked; the scheduled 08:00 pairs are all valid, so river-level regression is not."""
    obs, av = [], []
    for g in ("A1", "B1"):
        for y, peak in FULL:
            o, a = season(g, y, peak, below=9.5)
            obs += o; av += [dict(x, readings_expected=24) for x in a]
    ob = pd.DataFrame(obs); el = EL.build(ob, pd.DataFrame(av), thresholds(("A1", "B1")), stations(("A1", "B1")))
    r = assess(ob, el)
    occ, lv = r["occurrence_24h"], r["level_24h"]
    assert occ["counts"]["negative"] == 0 and occ["status"] == "blocked" and "At least one eligible negative example" in occ["blockers"]
    assert occ["exclusions"]["unknown_by_primary_reason"].get("missing_observations", 0) > 0
    assert lv["status"] == "requirements_met_pending_review" and lv["counts"]["usable"] > 0


def test_single_station_or_single_episode_is_not_enough():
    ob, el = multi(FULL, gauges=("A1",))
    occ = assess(ob, el)["occurrence_24h"]
    unmet = [q["id"] for q in occ["requirements"] if not q["met"]]
    assert occ["status"] == "blocked" and "training_positive_diversity" in unmet and "training_negative_diversity" in unmet
    ob, el = multi([("2000", 3), ("2012", 3), ("2018", 3)] + [("2005", None)])        # 1 training episode per station
    occ = assess(ob, el)["occurrence_24h"]
    assert occ["coverage"]["train"]["positive_episodes"] == 2                       # 2 stations x 1 episode
    ob, el = multi([("2000", 3), ("2012", 3), ("2018", 3)], gauges=("A1", "B1"))
    occ = assess(ob, el, groups={"A1": "same", "B1": "same"})["occurrence_24h"]     # e.g. gauges 562 and 636
    assert occ["coverage"]["positive"]["stations"] == 1 and "training_positive_diversity" in [q["id"] for q in occ["requirements"] if not q["met"]]


def test_a_block_without_one_class_blocks():
    ob, el = multi([("2000", 3), ("2005", 4), ("2012", None), ("2018", 3)])
    occ = assess(ob, el)["occurrence_24h"]
    assert occ["by_block"]["validation"]["positive"] == 0 and occ["status"] == "blocked"
    assert "both_classes_in_every_block" in [q["id"] for q in occ["requirements"] if not q["met"]]


def test_episode_rule_merges_overlapping_windows():
    pos = pd.DataFrame({"gauge_id": ["A1"] * 4, "station_group": ["s"] * 4,
                        "issue_date": ["2000-08-01", "2000-08-02", "2000-08-04", "2000-08-05"]})
    assert readiness._episodes(pos, 1).nunique() == 2                       # 24 h: day 2 -> 4 is a break
    assert readiness._episodes(pos, 2).nunique() == 1                       # 48 h: windows touch


def test_unknown_is_never_counted_as_a_class():
    ob, el = multi(FULL)
    smp = readiness.assess_samples(ob, el, 24)
    occ = assess(ob, el)["occurrence_24h"]["counts"]
    assert occ["unknown"] == int((smp["occurrence"] == "unknown").sum()) > 0
    assert occ["positive"] + occ["negative"] + occ["unknown"] + occ["labelled_but_no_rainfall"] == len(smp) == occ["candidate_samples"]
    assert occ["negative"] == int((smp["occurrence"] == "negative").sum())


def test_test_fixtures_never_qualify(tmp_path):
    ob, el = multi(FULL)
    r = assess(ob, el, fixture=True)
    assert all(v["status"] == "blocked" and v["blockers"][0] == "Test fixture: never real training data" and v["counted_from_test_fixture"]
               for v in r.values())
    obs = [reading("739", d, 36.0, "good") for d in D]; av = [avail("739", d, 1, 1) for d in D]
    rec = write_delivery(tmp_path, obs, av)
    rep, tables = validate(rec, allow_test_fixture=True)
    val = tmp_path / "validated"; publish(rep, tables, rec, val)
    rp = json.loads((val / "VALIDATION_REPORT.json").read_text(encoding="utf-8"))
    assert rp["training_approved"] is False and rp["observation_availability"]["passed"] is True
    assert all(v["status"] == "blocked" for v in rp["training_readiness"].values())
    tr = observations.training_readiness(val, allow_test_fixture=True)
    assert all(v["status"] == "blocked" for v in tr.values())
    tr = observations.training_readiness(val)                                 # outside the tests a fixture is never served
    assert all(v["status"] == "no_observations" for v in tr.values())
    rp["test_fixture"] = False
    for v in rp["training_readiness"].values():                               # a tampered report cannot unblock a fixture:
        v["status"] = "requirements_met_pending_review"; v["blockers"] = []
    (val / "VALIDATION_REPORT.json").write_text(json.dumps(rp))               # delivery.json still names a fixture and
    rep2, _ = validate(rec)                                                   # the command-line validator refuses it
    assert not rep2.passed


def test_old_reports_without_task_readiness_are_not_assessed(tmp_path):
    obs = [reading("739", d, 36.0, "good") for d in D]; av = [avail("739", d, 1, 1) for d in D]
    rec = write_delivery(tmp_path, obs, av)
    rep, tables = validate(rec, allow_test_fixture=True)
    val = tmp_path / "validated"; publish(rep, tables, rec, val)
    rp = json.loads((val / "VALIDATION_REPORT.json").read_text(encoding="utf-8"))
    rp.pop("training_readiness"); rp["training_ready"] = True                 # a report from the earlier validator
    (val / "VALIDATION_REPORT.json").write_text(json.dumps(rp))
    tr = observations.training_readiness(val, allow_test_fixture=True)
    assert all(v["status"] == "no_observations" and "not been assessed" in v["blockers"][0] for v in tr.values())


# ================================================================ 3. availability separate from readiness
def test_status_reports_availability_only():
    s = observations.status()
    assert "training_ready" not in s and "training_readiness" not in s and s["available"] is False


def test_readiness_endpoint_keeps_the_two_states_apart():
    r = client.get("/forecast/readiness")
    assert r.status_code == 200
    b = r.json()
    assert set(b) >= {"observation_availability", "training_readiness", "training_approved", "models"}
    assert b["observation_availability"]["available"] is False and "Says nothing about whether a model can be trained" in b["observation_availability"]["meaning"]
    assert [(t["task"], t["horizon_h"]) for t in b["training_readiness"]] == [("occurrence", 24), ("occurrence", 48), ("level", 24), ("level", 48)]
    assert all(t["status"] == "no_observations" and t["training_approved"] is False and t["counts"] is None for t in b["training_readiness"])
    assert b["training_approved"] is False and [(m["task"], m["horizon_h"]) for m in b["models"] if m["trained"]] == [("level", 24)]
    m = client.get("/forecast/meta").json()
    assert m["training_readiness"] == b["training_readiness"] and m["observation_availability"] == b["observation_availability"]


def test_meta_when_observations_validated_still_says_training_not_approved(monkeypatch):
    monkeypatch.setattr(observations, "status", lambda *a, **k: {"available": True, "reason": None, "validated_at": "2026-12-01T00:00:00+00:00"})
    blocked = readiness.unavailable("x")
    for v in blocked.values():
        v["status"] = "blocked"
    monkeypatch.setattr(observations, "training_readiness", lambda *a, **k: blocked)
    m = service.meta()
    codes = [r["code"] for r in m["unavailable_reasons"]]
    assert "training_not_approved" in codes and "observations_unavailable" not in codes
    assert m["observation_availability"]["available"] is True and all(t["status"] == "blocked" for t in m["training_readiness"])


def test_registry_shows_trained_or_validated_only_for_a_real_model_file(tmp_path, monkeypatch):
    monkeypatch.setattr(registry, "MODELS_DIR", tmp_path)
    monkeypatch.setattr(registry, "HERE", tmp_path / "a" / "b")
    d = tmp_path / "occurrence_24h"; d.mkdir()
    card = {"validation": {"passed": True, "metrics": {"pr_auc": 0.5}}, "calibration": {"passed": True}}
    (d / "model_card.json").write_text(json.dumps(card))                     # a card alone is not a model
    s = registry.model_status("occurrence", 24)
    assert s["status"] == "invalid_model_card" and not s["trained"] and not s["validated"] and s["metrics"] is None
    (d / "model.bin").write_bytes(b"TEST FIXTURE bytes, not a model")
    card |= {"artifact": "model.bin", "artifact_sha256": "0" * 64}
    (d / "model_card.json").write_text(json.dumps(card))
    assert registry.model_status("occurrence", 24)["status"] == "invalid_model_card"            # hash mismatch
    import hashlib
    card["artifact_sha256"] = hashlib.sha256((d / "model.bin").read_bytes()).hexdigest()
    (d / "model_card.json").write_text(json.dumps(card))
    s = registry.model_status("occurrence", 24)
    assert s["trained"] and s["validated"] and s["status"] == "validated"
    assert registry.model_status("level", 48)["status"] == "not_trained"


def test_only_the_24h_level_model_is_trained_and_nothing_is_predicted_without_observations():
    cards = {p.parent.name for p in registry.MODELS_DIR.rglob("model_card.json")}
    assert cards == {"level_24h"}                              # trained 4 December 2026 on the project owner's instruction
    rep = ROOT / "data" / "cwc" / "validated" / "VALIDATION_REPORT.json"          # a real delivery may be installed
    assert not rep.exists() or json.loads(rep.read_text(encoding="utf-8"))["training_approved"] is False
    for task in ("occurrence", "level"):
        r = client.post(f"/forecast/{task}", json={"gauge_id": "739", "issue_time": "2019-08-01T08:00:00+05:30", "horizon_h": 24})
        assert r.status_code == 503 and r.json()["prediction"] is None


def test_page_shows_only_the_registry_model_and_never_hardcodes_a_trained_state():
    """Readiness and the untrained tasks stay in the API and the docs (8 December 2026: not shown on the demo page).
    The page shows the 24-hour level model only when the registry says it is trained, always marked Experimental."""
    src = (ROOT / "components" / "platform" / "forecast-view.tsx").read_text(encoding="utf-8")
    assert "model?.trained" in src and "forecast-unavailable" in src             # trained state comes from /forecast/meta
    assert "probe('level'" in src and "probe('occurrence'" not in src and "HORIZON = 24 as const" in src
    assert "<ExperimentalTag />" in src and "Experimental" in (ROOT / "components" / "platform" / "level-evaluation.tsx").read_text(encoding="utf-8")
    assert "Approved for training" not in src and "Ready for training" not in src and "training_approved" not in src
    api = (ROOT / "lib" / "forecast-api.ts").read_text(encoding="utf-8")
    assert "training_readiness" in api and "observation_availability" in api and "readiness: () =>" in api
