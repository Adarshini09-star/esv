# Forecasting feature dictionary

Generated from `backend/forecast/feature_dictionary.py` (do not edit by hand). D = issue date; t = 08:00 IST on D.

## Rainfall

| Feature | Unit | Source | Time definition | Missing values | Status | Note |
| --- | --- | --- | --- | --- | --- | --- |
| `rain_1d_mm` | mm | IPED daily catchment rainfall (Peringiyil et al., 2025), area-weighted over the INDOFLOODS catchment; M1/IPED/iped_daily_catchment.parquet | Sum of the 1 IPED day(s) D-2 .. D-2 (catchment mean) | NaN if any IPED day in the window is missing; the window's missing-day count is reported separately | available | Same definition as API_1d_mm in M1/IPED/scripts/event_feature_extractor.py, which ends at D-1; here it ends at D-2 because of the 08:00 IST issue time |
| `rain_3d_mm` | mm | IPED daily catchment rainfall (Peringiyil et al., 2025), area-weighted over the INDOFLOODS catchment; M1/IPED/iped_daily_catchment.parquet | Sum of the 3 IPED day(s) D-4 .. D-2 (catchment mean) | NaN if any IPED day in the window is missing; the window's missing-day count is reported separately | available | Same definition as API_3d_mm in M1/IPED/scripts/event_feature_extractor.py, which ends at D-1; here it ends at D-2 because of the 08:00 IST issue time |
| `rain_5d_mm` | mm | IPED daily catchment rainfall (Peringiyil et al., 2025), area-weighted over the INDOFLOODS catchment; M1/IPED/iped_daily_catchment.parquet | Sum of the 5 IPED day(s) D-6 .. D-2 (catchment mean) | NaN if any IPED day in the window is missing; the window's missing-day count is reported separately | available | Same definition as API_5d_mm in M1/IPED/scripts/event_feature_extractor.py, which ends at D-1; here it ends at D-2 because of the 08:00 IST issue time |
| `rain_7d_mm` | mm | IPED daily catchment rainfall (Peringiyil et al., 2025), area-weighted over the INDOFLOODS catchment; M1/IPED/iped_daily_catchment.parquet | Sum of the 7 IPED day(s) D-8 .. D-2 (catchment mean) | NaN if any IPED day in the window is missing; the window's missing-day count is reported separately | available | Same definition as API_7d_mm in M1/IPED/scripts/event_feature_extractor.py, which ends at D-1; here it ends at D-2 because of the 08:00 IST issue time |
| `rain_10d_mm` | mm | IPED daily catchment rainfall (Peringiyil et al., 2025), area-weighted over the INDOFLOODS catchment; M1/IPED/iped_daily_catchment.parquet | Sum of the 10 IPED day(s) D-11 .. D-2 (catchment mean) | NaN if any IPED day in the window is missing; the window's missing-day count is reported separately | available | Same definition as API_10d_mm in M1/IPED/scripts/event_feature_extractor.py, which ends at D-1; here it ends at D-2 because of the 08:00 IST issue time |
| `rain_30d_mm` | mm | IPED daily catchment rainfall (Peringiyil et al., 2025), area-weighted over the INDOFLOODS catchment; M1/IPED/iped_daily_catchment.parquet | Sum of the 30 IPED day(s) D-31 .. D-2 (catchment mean) | NaN if any IPED day in the window is missing; the window's missing-day count is reported separately | available | Rolling 30-day sum |
| `api_k085_mm` | mm | IPED daily catchment rainfall (Peringiyil et al., 2025), area-weighted over the INDOFLOODS catchment; M1/IPED/iped_daily_catchment.parquet | Antecedent precipitation index: sum over j = 1..10 of P(D-2-j+1) x 0.85^j (newest day D-2) | NaN if any of the 10 days is missing | available | Same as API_decay_k85_mm in the IPED event extractor, shifted to end at D-2 |
| `api_k090_mm` | mm | IPED daily catchment rainfall (Peringiyil et al., 2025), area-weighted over the INDOFLOODS catchment; M1/IPED/iped_daily_catchment.parquet | Antecedent precipitation index: sum over j = 1..10 of P(D-2-j+1) x 0.9^j (newest day D-2) | NaN if any of the 10 days is missing | available | Same as API_decay_k90_mm in the IPED event extractor, shifted to end at D-2 |
| `rain_spread_1d_mm` | mm | IPED daily catchment rainfall (Peringiyil et al., 2025), area-weighted over the INDOFLOODS catchment; M1/IPED/iped_daily_catchment.parquet | IPED ensemble standard deviation for day D-2 (catchment mean) | NaN if missing | available |  |
| `rain_spread_mean_10d_mm` | mm | IPED daily catchment rainfall (Peringiyil et al., 2025), area-weighted over the INDOFLOODS catchment; M1/IPED/iped_daily_catchment.parquet | Mean of the ensemble standard deviation over IPED days D-11 .. D-2 | Mean of available days (as in the IPED event extractor); NaN if all 10 are missing | available |  |

## Rainfall quality

| Feature | Unit | Source | Time definition | Missing values | Status | Note |
| --- | --- | --- | --- | --- | --- | --- |
| `rain_missing_days_10d` | days | IPED daily catchment rainfall (Peringiyil et al., 2025), area-weighted over the INDOFLOODS catchment; M1/IPED/iped_daily_catchment.parquet | Number of IPED days D-11 .. D-2 with no rainfall value | Never missing | available |  |
| `rain_missing_days_30d` | days | IPED daily catchment rainfall (Peringiyil et al., 2025), area-weighted over the INDOFLOODS catchment; M1/IPED/iped_daily_catchment.parquet | Number of IPED days D-31 .. D-2 with no rainfall value | Never missing | available |  |
| `rain_missing_area_fraction_10d` | fraction (0-1) | IPED daily catchment rainfall (Peringiyil et al., 2025), area-weighted over the INDOFLOODS catchment; M1/IPED/iped_daily_catchment.parquet | Mean IPED missing_area_fraction over days D-11 .. D-2 (share of the catchment without grid coverage) | NaN if all 10 are missing | available |  |

## Calendar

| Feature | Unit | Source | Time definition | Missing values | Status | Note |
| --- | --- | --- | --- | --- | --- | --- |
| `issue_month` | month (1-12) | issue time | Calendar month of D (IST) | Never missing | available |  |
| `month_sin` | unitless | issue time | sin(2 pi (month - 1) / 12) | Never missing | available |  |
| `month_cos` | unitless | issue time | cos(2 pi (month - 1) / 12) | Never missing | available |  |
| `is_monsoon` | 0/1 | issue time | 1 if D falls in June-September (south-west monsoon) | Never missing | available |  |
| `issue_year` | year | issue time | Calendar year of D | Never missing | analysis_only | For temporal analysis and splits; not a default model input (it would let a model learn calendar trends) |

## Static

| Feature | Unit | Source | Time definition | Missing values | Status | Note |
| --- | --- | --- | --- | --- | --- | --- |
| `catchment_area_km2` | km2 | INDOFLOODS metadata_indofloods.csv ('Catchment Area', delineated from the catchment shapefile) | Static | NaN if missing; never imputed by the pipeline | available |  |
| `drainage_area` | as published (unit not stated in INDOFLOODS documentation) | INDOFLOODS catchment_characteristics_indofloods.csv (Kuntla & Saharia, 2025) | Static | As above | available |  |
| `stream_order` | Strahler order | INDOFLOODS catchment_characteristics_indofloods.csv (Kuntla & Saharia, 2025) | Static | As above | available |  |
| `catchment_relief` | as published (unit not stated in INDOFLOODS documentation) | INDOFLOODS catchment_characteristics_indofloods.csv (Kuntla & Saharia, 2025) | Static | As above | available |  |
| `relief_ratio` | ratio | INDOFLOODS catchment_characteristics_indofloods.csv (Kuntla & Saharia, 2025) | Static | As above | available |  |
| `drainage_density` | as published (unit not stated in INDOFLOODS documentation) | INDOFLOODS catchment_characteristics_indofloods.csv (Kuntla & Saharia, 2025) | Static | As above | available |  |
| `form_factor` | ratio | INDOFLOODS catchment_characteristics_indofloods.csv (Kuntla & Saharia, 2025) | Static | As above | available |  |
| `circularity_ratio` | ratio | INDOFLOODS catchment_characteristics_indofloods.csv (Kuntla & Saharia, 2025) | Static | As above | available |  |
| `compactness_coefficient` | ratio | INDOFLOODS catchment_characteristics_indofloods.csv (Kuntla & Saharia, 2025) | Static | As above | available |  |
| `sinuosity_index` | ratio | INDOFLOODS catchment_characteristics_indofloods.csv (Kuntla & Saharia, 2025) | Static | As above | available |  |
| `maximal_flow_length` | as published (unit not stated in INDOFLOODS documentation) | INDOFLOODS catchment_characteristics_indofloods.csv (Kuntla & Saharia, 2025) | Static | As above | available |  |
| `catchment_length` | as published (unit not stated in INDOFLOODS documentation) | INDOFLOODS catchment_characteristics_indofloods.csv (Kuntla & Saharia, 2025) | Static | As above | available |  |
| `basin_magnitude` | count | INDOFLOODS catchment_characteristics_indofloods.csv (Kuntla & Saharia, 2025) | Static | As above | available |  |
| `channel_frequency` | as published (unit not stated in INDOFLOODS documentation) | INDOFLOODS catchment_characteristics_indofloods.csv (Kuntla & Saharia, 2025) | Static | As above | available |  |
| `ruggedness_number` | as published (unit not stated in INDOFLOODS documentation) | INDOFLOODS catchment_characteristics_indofloods.csv (Kuntla & Saharia, 2025) | Static | As above | available |  |
| `annual_precipitation_mm` | mm | INDOFLOODS catchment_characteristics_indofloods.csv (Kuntla & Saharia, 2025) (WorldClim Bio12) | Climatological normal | As above | available |  |
| `precip_wettest_month_mm` | mm | INDOFLOODS catchment_characteristics_indofloods.csv (Kuntla & Saharia, 2025) (WorldClim Bio13) | Climatological normal | As above | available |  |
| `precip_wettest_quarter_mm` | mm | INDOFLOODS catchment_characteristics_indofloods.csv (Kuntla & Saharia, 2025) (WorldClim Bio16) | Climatological normal | As above | available |  |
| `precip_seasonality_cv` | % (coefficient of variation) | INDOFLOODS catchment_characteristics_indofloods.csv (Kuntla & Saharia, 2025) (WorldClim Bio15) | Climatological normal | As above | available |  |
| `annual_mean_temperature_c` | degC | INDOFLOODS catchment_characteristics_indofloods.csv (Kuntla & Saharia, 2025) (WorldClim Bio1) | Climatological normal | As above | available |  |
| `climate_class` | category | INDOFLOODS catchment_characteristics_indofloods.csv (Kuntla & Saharia, 2025) (Koppen-Geiger major group) | Static | 'No dominant class' kept as published; NaN if missing | available |  |
| `land_cover` | category | INDOFLOODS catchment_characteristics_indofloods.csv (Kuntla & Saharia, 2025) (ESA CCI-LC 2015) | Static (2015 snapshot) | As above | available |  |
| `soil_type` | category | INDOFLOODS catchment_characteristics_indofloods.csv (Kuntla & Saharia, 2025) (WRB) | Static | As above | available |  |
| `lithology` | category | INDOFLOODS catchment_characteristics_indofloods.csv (Kuntla & Saharia, 2025) (GLiM) | Static | As above | available |  |

## Station

| Feature | Unit | Source | Time definition | Missing values | Status | Note |
| --- | --- | --- | --- | --- | --- | --- |
| `latitude` | degrees N | backend/research/data/stations.csv (INDOFLOODS metadata + CWC gauge inventory; Stage 6 station typing) | Static | Never missing for the 155 gauges | available |  |
| `longitude` | degrees E | backend/research/data/stations.csv (INDOFLOODS metadata + CWC gauge inventory; Stage 6 station typing) | Static | Never missing for the 155 gauges | available |  |
| `station_type` | category: river | reservoir | barrage | unknown | backend/research/data/stations.csv (INDOFLOODS metadata + CWC gauge inventory; Stage 6 station typing) | Static (Stage 6 typing) | 'unknown' where evidence was insufficient (41 gauges) | available |  |
| `is_regulated` | 0/1 | backend/research/data/stations.csv (INDOFLOODS metadata + CWC gauge inventory; Stage 6 station typing) | 1 if station_type is reservoir or barrage | Unknown types are 0 and are reported separately | available |  |
| `stage_only` | 0/1 | backend/research/data/stations.csv (INDOFLOODS metadata + CWC gauge inventory; Stage 6 station typing) (streamflow_entries = 0) | Static | Never missing | available |  |
| `warning_level_m` | m (gauge datum) | backend/research/data/stations.csv (INDOFLOODS metadata + CWC gauge inventory; Stage 6 station typing) | Threshold as published; the date it took effect is not yet known | Never missing | available | Context only: used to express levels relative to warning and to define labels. Not a stand-alone model input, because it identifies the gauge. |
| `danger_level_m` | m (gauge datum) | backend/research/data/stations.csv (INDOFLOODS metadata + CWC gauge inventory; Stage 6 station typing) | As above | NaN at gauges 562 and 636 | available | Context only, as above |

## Level

| Feature | Unit | Source | Time definition | Missing values | Status | Note |
| --- | --- | --- | --- | --- | --- | --- |
| `level_m` | m (gauge datum) | CWC water-level observations, Manual stream (NWDP; validated delivery in data/cwc/validated, contract in docs/forecast/CWC_DATA_CONTRACT.md) | Latest eligible reading at or before t (08:00 IST on D: the exact 08:00 Manual reading when it exists); eligible = good under the primary quality policy (good or estimated under including_estimated) | NaN if no reading within 36 h before t | contract_only |  |
| `level_obs_time` | ISO 8601 with offset | CWC water-level observations, Manual stream (NWDP; validated delivery in data/cwc/validated, contract in docs/forecast/CWC_DATA_CONTRACT.md) | Timestamp of that reading | NaN if none | contract_only |  |
| `level_minus_warning_m` | m | CWC water-level observations, Manual stream (NWDP; validated delivery in data/cwc/validated, contract in docs/forecast/CWC_DATA_CONTRACT.md) and the dated CWC thresholds | level_m minus the warning level in force on the date of that reading (dated thresholds; never the latest value) | NaN if either is missing | contract_only |  |
| `level_change_1d_m` | m | CWC water-level observations, Manual stream (NWDP; validated delivery in data/cwc/validated, contract in docs/forecast/CWC_DATA_CONTRACT.md) | level_m minus the latest eligible reading at or before t - 24 h (within 12 h of it); excluded readings are never substituted | NaN if either reading is missing or excluded | contract_only |  |
| `level_change_3d_m` | m | CWC water-level observations, Manual stream (NWDP; validated delivery in data/cwc/validated, contract in docs/forecast/CWC_DATA_CONTRACT.md) | As above with t - 72 h | As above | contract_only |  |
| `level_change_7d_m` | m | CWC water-level observations, Manual stream (NWDP; validated delivery in data/cwc/validated, contract in docs/forecast/CWC_DATA_CONTRACT.md) | As above with t - 168 h | As above | contract_only |  |
| `level_max_30d_m` | m (gauge datum) | CWC water-level observations, Manual stream (NWDP; validated delivery in data/cwc/validated, contract in docs/forecast/CWC_DATA_CONTRACT.md) | Maximum eligible reading in (t - 30 d, t] | NaN if fewer than 15 days with an eligible reading in the window | contract_only |  |

## Level quality

| Feature | Unit | Source | Time definition | Missing values | Status | Note |
| --- | --- | --- | --- | --- | --- | --- |
| `level_age_hours` | hours | CWC water-level observations, Manual stream (NWDP; validated delivery in data/cwc/validated, contract in docs/forecast/CWC_DATA_CONTRACT.md) | t minus level_obs_time | NaN if none | contract_only |  |
| `level_readings_30d` | count | CWC water-level observations, Manual stream (NWDP; validated delivery in data/cwc/validated, contract in docs/forecast/CWC_DATA_CONTRACT.md) | Number of days with at least one eligible reading in (t - 30 d, t] | Never missing | contract_only |  |
| `level_readings_excluded_30d` | count | CWC water-level observations, Manual stream (NWDP; validated delivery in data/cwc/validated, contract in docs/forecast/CWC_DATA_CONTRACT.md) | Readings in (t - 30 d, t] not used under the quality policy (suspect, missing, and estimated under the primary policy) | Never missing | contract_only |  |
| `level_uses_estimated` | 0/1 | CWC water-level observations, Manual stream (NWDP; validated delivery in data/cwc/validated, contract in docs/forecast/CWC_DATA_CONTRACT.md) | 1 if any value above used an estimated reading (only possible under the including_estimated policy) | Never missing | contract_only | Rows with 1 are evaluated separately from good-only rows |
| `level_quality_worst_30d` | category: good | suspect | estimated | missing | CWC water-level observations, Manual stream (NWDP; validated delivery in data/cwc/validated, contract in docs/forecast/CWC_DATA_CONTRACT.md) | Worst quality flag among readings in (t - 30 d, t] | 'missing' if there are no readings | contract_only |  |

## Excluded static attributes

| Attribute | Reason |
| --- | --- |
| 1990-2015 socio-economic (GDP PPP, GDP per capita, HDI, night light, road density, urban %, population) | Dated 1990-2015; out of date for any issue time after 2015 and not a physical flood driver. Excluded from forecasting models. |
| Elongation Ratio | Published values are about 1e-10 for every catchment (a unit or computation error), so they carry no information. |
| Stream counts and lengths by order (1st-8th), bifurcation and length ratios | 48 highly collinear morphometry columns; stream order, basin magnitude, channel frequency and drainage density summarise them. Can be revisited after a first model. |
| Remaining WorldClim temperature and dry-season precipitation variables | Weakly related to flood generation; the wet-season and annual values are kept. |

## Never allowed as model inputs

| Name | Reason |
| --- | --- |
| `flag_target_extreme` | V2 feature derived from the observed peak (target leakage). |
| `min_recorded_exceedance_m` | Derived from observed peaks. |
| `datum_caution` | Derived from observed peaks; used only to filter and report, never as an input. |
| `n_events` | Count of recorded floods over all years: encodes outcomes, including future ones. |
| `station_flag_target_extreme` | Derived from flag_target_extreme. |
| `peak_flood_level_m` | The outcome. |
| `exceedance_m` | The outcome. |
| `Event Duration (days)` | Outcome. |
| `Flood Type` | Outcome. |
| `Peak Discharge Q (cumec)` | Outcome. |
