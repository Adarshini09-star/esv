"""Step 1 of the NWDP integration: resumable, read-only extraction of matched-station records from the CWC raw
Manual / Telemetry CSVs (CWC_PREPROCESSING/raw/). Step 2 is backend/forecast/cwc/nwdp.py.

    python backend/forecast/cwc/nwdp_extract.py <CWC_PREPROCESSING folder> <output folder> [seconds per run]

Raw files are only read. Every original value is kept as text (value_raw, time_raw, rl_zero_raw, msl_raw); nothing is
averaged, filled or shifted. Writes <output>/parts/*.parquet and progress.json; run again until it prints ALL DONE (each
run stops after the time budget, so it works within short command limits), then merge the parts with --merge into
cwc_manual_matched_raw.parquet and cwc_telemetry_matched_raw.parquet.
Run on 3 December 2026: 41,096,461 raw rows read, 10,094,132 kept (8,528,039 Manual, 1,566,093 Telemetry)."""
import io, json, os, sys, time
import pandas as pd
if "--merge" in sys.argv:
    import glob
    import pyarrow.parquet as pq
    out = sys.argv[sys.argv.index("--merge") + 1]
    for s in ("manual", "telemetry"):
        w = None
        for f in sorted(glob.glob(os.path.join(out, "parts", f"{s}__*.parquet"))):
            t = pq.read_table(f)
            w = w or pq.ParquetWriter(os.path.join(out, f"cwc_{s}_matched_raw.parquet"), t.schema, compression="zstd")
            w.write_table(t.cast(w.schema))
        if w:
            w.close()
    sys.exit(0)
T0 = time.time(); SRC = sys.argv[1]; HERE = sys.argv[2]; BUDGET = float(sys.argv[3]) if len(sys.argv) > 3 else 150
os.makedirs(os.path.join(HERE, "parts"), exist_ok=True)
prog_p = os.path.join(HERE, "progress.json")
prog = json.load(open(prog_p)) if os.path.exists(prog_p) else {}
audit = pd.read_csv(os.path.join(SRC, "metadata", "station_matching_audit.csv"))
targets = set(audit.loc[audit["Matched"].astype(str).str.lower() == "true", "CWC_Station_lower"].astype(str).str.strip().str.lower())
KEEP = ["SlNo", "Station", "Basin", "River", "Latitude", "Longitude", "RL_of_zeroGauge", "MeanSeaLevel", "Data Acquisition Time"]
BLOCK = 48 * 1024 * 1024
files = []
for stream in ("manual", "telemetry"):
    for fn in sorted(os.listdir(os.path.join(SRC, "raw", stream))):
        files.append((stream, fn))
for stream, fn in files:
    key = f"{stream}/{fn}"; fp = os.path.join(SRC, "raw", stream, fn); size = os.path.getsize(fp)
    st = prog.get(key, {"offset": None, "part": 0, "rows_in": 0, "rows_out": 0, "done": False, "size": size})
    if st["done"]:
        continue
    with open(fp, "rb") as f:
        header = f.readline()
        cols = pd.read_csv(io.BytesIO(header)).columns.tolist()
        valcol = [c for c in cols if c.startswith("River Water Level")][0]
        if st["offset"] is None:
            st["offset"] = f.tell()
        f.seek(st["offset"])
        while True:
            if time.time() - T0 > BUDGET:
                prog[key] = st; json.dump(prog, open(prog_p, "w"), indent=1); print("PAUSED at", key, st["offset"], "/", size); sys.exit(0)
            block = f.read(BLOCK)
            if not block:
                st["done"] = True; break
            if not block.endswith(b"\n"):
                block += f.readline()
            df = pd.read_csv(io.BytesIO(header + block), dtype=str, keep_default_na=False, usecols=KEEP + [valcol])
            st["rows_in"] += len(df)
            df["st_lower"] = df["Station"].str.strip().str.lower()
            df = df[df["st_lower"].isin(targets)]
            if len(df):
                out = pd.DataFrame({"stream": stream, "source_file": fn, "sl_no": df["SlNo"], "station": df["Station"], "st_lower": df["st_lower"],
                                    "basin": df["Basin"], "river": df["River"], "lat": df["Latitude"], "lon": df["Longitude"],
                                    "rl_zero_raw": df["RL_of_zeroGauge"], "msl_raw": df["MeanSeaLevel"],
                                    "time_raw": df["Data Acquisition Time"], "value_raw": df[valcol]})
                out.to_parquet(os.path.join(HERE, "parts", f"{stream}__{fn}__{st['part']:04d}.parquet"), index=False)
                st["part"] += 1; st["rows_out"] += len(out)
            st["offset"] = f.tell()
    st["done"] = True; prog[key] = st; json.dump(prog, open(prog_p, "w"), indent=1)
print("ALL DONE", sum(v["rows_in"] for v in prog.values()), "rows read,", sum(v["rows_out"] for v in prog.values()), "kept")
