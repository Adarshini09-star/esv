# TerraSense Stage 8: final build

TerraSense — Historical Flood Intelligence and Decision-Support Platform: an interactive platform for analysing
historical flood events, station-level severity patterns and rainfall characteristics across India.

| Document | Content |
|---|---|
| [implementation_report.md](implementation_report.md) | What was built and why; architecture; data-integrity decisions; report security; archive; tests changed; Stage 7 erratum; known limits |
| [test_report.md](test_report.md) | Exact commands and results: 255 tests passed; type check; build; integrity; protected files; clean-copy setup |
| [change_log.md](change_log.md) | Every file created, modified, moved or removed, with a one-line reason |
| [rollback.md](rollback.md) | Backup before applying, how to apply, and how to roll back (code and database) |
| [deployment_and_setup.md](deployment_and_setup.md) | Local setup on macOS/Linux and Windows; deployment status (not tested) and the recommended topology |

## A 10-minute walkthrough for evaluators

1. **Overview (`/`), no sign-in.**
   - The figures each carry their source: 155 stations, 4,548 recorded events (1965–2020), 1,424 of 4,239 included events reached the danger level, a national average of 33.6%, and 3,665 past events with an experimental estimate. Each figure says whether it is an observation, derived from records, or an experimental estimate.
   - The station map shows station type by marker shape. The rate distribution, seasonality, decade and state views each have a "Show the numbers as a table" link.
2. **Stations.** Search for *Anandapur* (gauge 739). Its historical severe-flood rate is **55.1% (43 of 78)**. This is the primary output, and it is conditional on the warning level already having been reached.
   - Open event **739-75**. The panel shows the observed record, then the historical rainfall with its timing caveat, then the experimental estimate of **90.4%** beside the 55.4% historical rate, labelled *In-sample*.
   - Open **739-78** to see the *Held-out* statement (63.1%).
   - Try a reservoir (gauge 243): its rate is *Not applicable*, with no estimate. Try gauge 562: *Not available*, with no national average substituted.
3. **Analytics.**
   - See how long floods lasted, how far peaks went past the danger level, rainfall medians for events that did and did not become severe (association only), and seasonality.
   - Compare stations 739, 29 and 243 side by side.
4. **Model insights.**
   - All 3,665 estimates appear, in-sample and held-out, plotted against the station's historical rate (correlation 0.886 in-sample).
   - The approved held-out evaluation is quoted: a small, uncertain advantage.
   - The full methodology and limitations follow.
5. **Reports.**
   - Create an account (no other page needs one).
   - Save a station and an event, open the report, then print or save as PDF, or export CSV or JSON. Each report records the data hashes and the config version.
6. **About & sources.** Data versions and SHA-256 hashes, the full disclaimer, and the clearly labelled archive of the earlier interface study.

Use the moon/sun button in the header to switch between light and dark mode. Every page also works at phone width.

**What TerraSense is not:**
- an operational flood-warning system;
- a source of live monitoring, alerts or forecasts;
- a predictor of whether or when a future flood will occur.
