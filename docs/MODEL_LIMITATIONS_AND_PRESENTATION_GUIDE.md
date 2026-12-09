# 24-hour river-level model: limitations and presentation guide

For presenting the model in an academic setting. Every figure comes from `backend/forecast/models/level_24h/model_card.json` (model `level_24h_v1`). Method: [forecast/LEVEL_MODEL.md](forecast/LEVEL_MODEL.md).

## 1. The model in one paragraph

At 08:00 IST on a past date, the model predicts the river level at the next 08:00 manual reading, 24 hours later. It is an XGBoost model with 25 inputs: recent level changes, rainfall up to two days before, season, and catchment descriptors. It predicts the *change* from today's reading. It was fitted on 1991–2015 data from 106 stations (200,823 samples), and tested once on 2016–2020, which played no part in building or choosing it. It is labelled **experimental** and runs on historical dates only.

## 2. Performance metrics

### Test years, 2016–2020

Compared with simply assuming tomorrow's level equals today's (the "no change" baseline, also called persistence):

| Group | Readings | Model MAE | No-change MAE | Better by |
|---|---:|---:|---:|---:|
| **All stations** | 167,921 | **0.173 m** | 0.182 m | **5.3%** |
| Near or above the warning level | 15,995 | 0.317 m | 0.315 m | −0.5% |
| Datum-consistent stations and days | 146,734 | 0.161 m | 0.172 m | 6.0% |
| Stations not seen in training | 15,154 | 0.160 m | 0.162 m | 1.0% |
| Rivers | 134,894 | 0.170 m | 0.180 m | 6.0% |
| Barrages | 1,561 | 0.095 m | 0.098 m | 3.1% |
| Reservoirs | 8,386 | 0.130 m | 0.127 m | −2.2% |
| Type not established | 23,080 | 0.212 m | 0.220 m | 3.7% |

MAE is the average size of the error in metres.

**By size of the actual change:**

| Actual change in 24 h | Readings | Model MAE | No-change MAE |
|---|---:|---:|---:|
| Under 0.1 m | 116,932 | 0.027 m | 0.023 m |
| 0.1 to 0.5 m | 36,830 | 0.206 m | 0.225 m |
| Over 0.5 m | 14,159 | 1.292 m | 1.383 m |

**Other measures**

| Measure | Value |
|---|---|
| RMSE | 0.82 m (0.8247); no change: 0.8343 m |
| Stations better than no change | 109 of 124 |
| Median improvement per station | 4.8% |
| Error share of the five worst stations | 11% (gauges 922, 846, 877, 925, 684) |
| Residuals (predicted minus recorded) | median −0.001 m, mean −0.037 m; 90% between −0.51 m and +0.29 m |

**Other baselines on the test years**

| Baseline | Readings | MAE | RMSE |
|---|---:|---:|---:|
| No change | 167,921 | 0.182 m | 0.834 m |
| Continue the last day's trend | 164,964 | 0.262 m | 1.277 m |
| Usual level for the month (gauge × month, 1991–2010) | 41,522 | 1.101 m | 2.040 m |

The monthly baseline exists only for gauges and months present in 1991–2010, so it covers about a quarter of the test readings.

### Validation years, 2011–2015

Fitted on 1991–2010 only: MAE 0.165 m against 0.175 m for no change (5.6% better), RMSE 0.577 m, 54,658 readings. The pass rule was fixed in advance: at least 5% better than no change, no worse near the warning level, and better at half the stations. In each of two rounds, the candidate with the lowest validation MAE was checked against it. Round 1's failed near the warning level (0.330 m against 0.325 m); round 2's passed (0.322 m against 0.325 m). The rule was never changed.

## 3. Three numbers that need explaining

### R² = 1.0000 is not perfect prediction

The R² of the predicted level is 0.99999 (shown as 1.0000). R² compares the model's errors with how much the *target* varies. Here the target is a river level in metres above sea level, and gauges sit at very different heights: their warning levels range from 2.5 m to about 1,500 m. That spread is enormous compared with any day's error, so R² of the level is close to 1 for almost any sensible prediction. **Assuming the level doesn't change scores nearly the same (0.99999).** It says the model knows roughly where each river is, which isn't the question.

### 2.3%: the share of day-to-day change it explains

The real question is the change from one morning to the next. Measured against the no-change prediction, the model removes **2.3%** of the squared error: 1 − (0.8247 / 0.8343)² = 0.023. This is the honest "R² of the change", and it is small. Most daily changes are tiny, and the big ones are hard to foresee from rainfall up to two days before.

These numbers do not conflict. MAE improves 5.3%; squared error, which is dominated by a few large errors, improves 2.3%. The model helps most on typical days and least on the rare large jumps.

### 109 of 124 stations: the gain is broad

Each of the 124 test stations has at least 100 test readings. The model beats no change at 109 of them, with a median improvement of 4.8%. The five worst stations account for only 11% of the total error. So the overall result isn't driven by a few gauges.

## 4. The five limitations

### 1. Past dates only; not a live forecast

**Statement:** it runs on past dates only (1991–2023); it is not a live forecast and issues no warnings.

**Why:** every input comes from historical files: CWC manual readings and IPED rainfall, which ends on 31 December 2023. TerraSense has no live feed. Predictions exist to show what the model would have said, beside what was recorded.

### 2. One scheduled reading, not the daily peak

**Statement:** it predicts one scheduled reading at 08:00 IST, not the highest level of the day.

**Why:** the target is the 08:00 reading 24 hours later, because that is the reading CWC takes reliably every day. A flood can peak and fall between readings, and the model would not show it.

### 3. No better near the warning level

**Statement:** near the warning level it is no more accurate than assuming the level stays the same.

**Why:** on test readings at or within 1 m of the warning level, its error is 0.317 m against 0.315 m for no change (−0.5%). These are the moments that matter for floods. In validation it was slightly better (0.322 m against 0.325 m), but that margin did not hold. **This is the main reason it must not be used for warnings.**

### 4. Weak at reservoirs and unseen stations

**Statement:** at reservoirs, and at stations it never saw in training, it adds little or nothing.

**Why:** reservoir levels follow gate operations, which are not in the data; there the model is 2.2% *worse* than no change. At stations absent from training it is only 1.0% better. Most of its gain comes from stations it learned from.

### 5. Needs an exact 08:00 reading and rainfall

**Statement:** it needs a good reading at exactly 08:00 IST and IPED rainfall; otherwise it gives no prediction.

**Why:** it never substitutes an older reading or fills a gap. It refuses when there is no good 08:00 reading, when the gauge's reference level is uncertain that day, or when rainfall is missing (always after 2023). A missing prediction is a deliberate refusal, not an error.

## 5. Suggested explanations for the presentation

| Point | Suggested wording |
|---|---|
| What it does | "For any past date, TerraSense shows what the model would have predicted for the next morning's river level, next to what was actually recorded." |
| How we tested it | "We split by time. We trained on 1991 to 2015 and tested once on 2016 to 2020, years the model never saw. We compared it with the simplest rule: tomorrow equals today." |
| Result | "It is 5.3% more accurate on average, and it beats that rule at 109 of 124 stations. The gain is real and consistent, but modest." |
| Honest limit | "Near the warning level, where it matters most, it is no better than the simple rule. That's why we label it experimental, and it never issues warnings." |
| Why that's still useful | "It shows the full pipeline works on real data: validated readings, leakage-safe inputs, a fixed test, and honest comparison. And it shows what would be needed for real skill: upstream gauges and live rainfall." |
| Avoid saying | "Accurate", "predicts floods", "R² of 1", "real-time". |

## 6. Likely questions and accurate answers

**Q: Your R² is 1.0. Isn't that suspicious?**
It would be if we claimed it as accuracy. R² of the level is near 1 for any reasonable prediction, because gauges sit at very different heights. The no-change rule scores almost the same. The meaningful measure is the 2.3% of day-to-day change explained, plus MAE against the no-change baseline.

**Q: Only 5.3% better. Is that worth it?**
It is a real, consistent improvement (109 of 124 stations) on data the model never saw. But it's modest, and it disappears near the warning level, so we present it as experimental research, not an operational tool.

**Q: Why not predict floods directly?**
We built the labels for that, but the historical data can't support a fair model. Before about 2011, stations were read hourly mainly when a flood was expected, so 55% of the training "days" are floods, against 6.5–8.8% later. A classifier would learn which days were watched, not when rivers flood. It is documented in `docs/forecast/FLOOD_OCCURRENCE_REVIEW.md`.

**Q: How do you know there's no data leakage?**
Inputs use only readings at or before 08:00 on the issue day, and rainfall up to two days before, because an IPED day may still be accumulating at 08:00. Years are split with 30-day gaps. The test years were opened once, after the model was chosen. Training and serving use the same feature code, and a test compares them row by row.

**Q: Why XGBoost and not Random Forest?**
On validation, all four Random Forest runs had a higher overall MAE than the no-change rule (0.177–0.178 m against 0.175 m). XGBoost trained on absolute error had the lowest validation MAE, so, as planned in advance, it was the candidate checked against the pass rule. Some XGBoost versions trained on squared error were better near the warning level, but only 1–3% better overall.

**Q: Why is it worse at reservoirs?**
Reservoir levels follow gate operations, which are not in the data. Rainfall and recent changes don't explain them.

**Q: What would improve it?**
Upstream gauge levels (water travelling downstream), rainfall for the issue day itself, and dated warning levels. None of these are in the current data.

**Q: Can I reproduce it?**
Yes. Three commands rebuild the table, select the model and evaluate it (`docs/forecast/LEVEL_MODEL.md`). Data checksums, library versions and the random seed are in the model card. `train_level verify` confirms that a rebuilt table is the data the model was trained on.
