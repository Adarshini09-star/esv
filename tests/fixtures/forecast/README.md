# Forecast test fixtures

- `iped_excerpt.csv`: **real** IPED daily catchment rainfall rows, copied unchanged from
  `M1/IPED/iped_daily_catchment.parquet` for gauges 739, 29 and 1010, 35 days before to 2 days after 16 recorded events.
- `iped_event_features_excerpt.csv`: the matching rows of `M1/IPED/iped_event_features.parquet` (the IPED event extractor's
  own output), used to prove that the generalised pipeline reproduces it.

No river-level readings are stored here. Tests that need levels build small arrays inside the test itself, each marked as
a test fixture; they are never written to `data/cwc/`, and the CWC validator refuses any delivery that calls itself test data.
