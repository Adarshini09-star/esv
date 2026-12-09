"""Storyboard, version 2: what appears on screen, tied to the narration sentences (build/timing.json).

Screenshot crops are (x, y, width) in pixels of the captured pages (1800 px wide); highlights are (x, y, w, h, seconds after
the shot starts). Every position comes from build/capture.json, measured on the real pages by src/capture.mjs, so the
storyboard follows the app's layout. Replay shots play the captured frame sequences (the app's own replay, one reading
per frame).
"""

NUMBER = {"intro": 1, "overview": 2, "stations": 3, "analytics": 4, "replay": 5, "models": 6, "outro": 7}
FULL = 1800


def build(timing, cap):
    B = lambda page, key: cap["screens"][page]["boxes"][key]

    def focus(box, pad=70, minw=1150):
        x, y, w, h = box
        cw = min(FULL, max(minw, w + 2 * pad))
        return (max(0, x - (cw - w) / 2), max(0, y - pad), cw)

    def hl(box, t_on=0.6):
        return (*box, t_on)

    seqs = cap["sequences"]
    n739 = len(seqs["replay_739"]["frames"])
    peak = max(range(n739), key=lambda i: float(seqs["replay_739"]["frames"][i]["level"] or 0))
    kf = seqs["replay_kerala"]["frames"]
    gap = next(i for i, f in enumerate(kf) if f["quality"] == "missing")
    k0, k1 = max(0, gap - 48), min(len(kf) - 1, gap + 4)

    def segs(sid, S, D):
        if sid == "intro":
            return [{"type": "intro", "t0": 0}]
        if sid == "outro":
            return [{"type": "outro", "t0": 0}]
        if sid == "overview":
            return [{"type": "screen", "t0": 0, "chip": "existing", "path": "/",
                     "points": [(S[0], "Home page: the main ways to explore"), (S[1], "Headline figures from the records"),
                                (S[2], "Station map · floods by month and by decade"), (S[3], "River readings: which stations, which years")],
                     "shots": [{"t": 0, "img": "landing", "path": "/", "from": (0, 0, 1800), "to": (120, 60, 1500)},
                               {"t": S[0] + 3.0, "img": "landing", "path": "/", "from": focus(B("landing", "features"), 40, 1800),
                                "to": focus(B("landing", "features"), 80, 1700)},
                               {"t": S[1], "img": "overview", "path": "/overview", "from": focus(B("overview", "figures"), 60, 1800),
                                "hl": [hl(B("overview", "figures"), 0.6)]},
                               {"t": S[2], "img": "overview", "path": "/overview", "from": focus(B("overview", "map"), 40, 1800),
                                "to": focus(B("overview", "seasonality"), 40, 1800)},
                               {"t": S[3], "img": "overview", "path": "/overview", "from": focus(B("overview", "coverage"), 50, 1800),
                                "hl": [hl(B("overview", "coverage"), 0.6)]}]}]
        if sid == "stations":
            return [{"type": "screen", "t0": 0, "chip": "existing", "path": "/stations",
                     "points": [(S[0], "Station explorer"), (S[1], "Search by station, river or state"),
                                (S[2], "Warning and danger levels · how often floods reached danger"),
                                (S[3], "River levels over the years · monthly rainfall"), (S[4], "Every recorded flood · notes on data gaps")],
                     "shots": [{"t": 0, "img": "stations_search", "path": "/stations", "from": (0, 80, 1800), "to": (0, 100, 1600)},
                               {"t": S[1], "img": "stations_search", "path": "/stations", "from": focus(B("stations_search", "search"), 60, 1300),
                                "hl": [hl(B("stations_search", "search"), 0.5)]},
                               {"t": S[2], "img": "station739", "path": "/stations?station=739", "from": focus(B("station739", "rate"), 60, 1500),
                                "hl": [hl(B("station739", "rate"), 0.6)]},
                               {"t": S[3], "img": "station739", "path": "/stations?station=739", "from": focus(B("station739", "levels"), 50, 1500),
                                "hl": [hl(B("station739", "levels"), 0.8)]},
                               {"t": S[4], "img": "station739", "path": "/stations?station=739", "from": focus(B("station739", "events"), 50, 1500),
                                "to": focus(B("station739", "events"), 50, 1400)}]}]
        if sid == "analytics":
            return [{"type": "screen", "t0": 0, "chip": "existing", "path": "/analytics",
                     "points": [(S[0], "Patterns across all recorded floods"), (S[1], "Duration · peaks past the danger level · rainfall"),
                                (S[2], "River levels over the years · compare 2–4 stations"), (S[3], "Every chart as a table")],
                     "shots": [{"t": 0, "img": "analytics", "path": "/analytics", "from": (0, 80, 1800), "to": (0, 110, 1700)},
                               {"t": S[1], "img": "analytics", "path": "/analytics", "from": focus(B("analytics", "duration"), 50, 1800),
                                "to": focus(B("analytics", "rainfall"), 50, 1800)},
                               {"t": S[2], "img": "analytics", "path": "/analytics", "from": focus(B("analytics", "levels"), 50, 1800),
                                "hl": [hl(B("analytics", "levels"), 0.6)]},
                               {"t": (S[2] + S[3]) / 2, "img": "analytics", "path": "/analytics", "from": focus(B("analytics", "compare"), 60, 1800),
                                "hl": [hl(B("analytics", "compare"), 0.5)]},
                               {"t": S[3], "img": "analytics", "path": "/analytics", "from": focus(B("analytics", "peak"), 60, 1800)}]}]
        if sid == "replay":
            return [{"type": "screen", "t0": 0, "chip": "replay", "path": "/replay",
                     "points": [(S[0], "Step through a recorded flood"), (S[1], "Choose a station and a recorded flood"),
                                (S[2], "Graph marker and river picture move together"), (S[3], "Dashed lines: warning and danger levels"),
                                (S[4], "Missing readings: shaded days, no water drawn"), (S[5], "Illustration only — not a flood simulation")],
                     "shots": [{"t": 0, "img": "replay", "path": "/replay?event=739-75", "from": focus(B("replay", "controls"), 60, 1800)},
                               {"t": S[1], "img": "replay", "path": "/replay?event=739-75", "from": focus(B("replay", "controls"), 60, 1800),
                                "to": focus(B("replay", "summary"), 60, 1800), "hl": [hl(B("replay", "controls"), 0.4)]},
                               {"t": S[2], "seq": "replay_739", "frames": (0, n739 - 1), "path": "/replay?event=739-75",
                                "from": (0, 70, 1800), "hold": 0.8, "play": S[4] - S[2] - 1.6},
                               {"t": S[4], "seq": "replay_kerala", "frames": (k0, k1), "path": "/replay?event=438-19",
                                "from": (0, 70, 1800), "hold": 0.6, "play": S[5] - S[4] - 1.4},
                               {"t": S[5], "seq": "replay_739", "frames": (peak, peak), "path": "/replay?event=739-75",
                                "from": (0, 70, 1800), "to": (40, 70, 1300)}]}]
        if sid == "models":
            return [{"type": "screen", "t0": 0, "chip": "experimental", "path": "/model",
                     "points": [(S[0], "Model insights: how well the models work"), (S[1], "V2: how far a recorded peak rose above warning"),
                                (S[2], "Experimental 24-hour river-level model"), (S[3], "A station, a past date · only data known at 08:00"),
                                (S[4], "Estimate · recorded level · “stays the same” comparison"),
                                (S[5], "2016–2020: about 5% better · 109 of 124 stations"), (S[6], "No better near the warning level · not a forecast")],
                     "shots": [{"t": 0, "img": "model", "path": "/model", "from": (0, 80, 1800), "to": focus(B("model", "summary"), 60, 1800),
                                "hl": [hl(B("model", "summary"), 2.5)]},
                               {"t": S[1], "img": "predict", "path": "/predict", "from": focus(B("predict", "result"), 60, 1800),
                                "hl": [hl(B("predict", "result"), 0.8)]},
                               {"t": S[2], "img": "forecast", "path": "/forecast", "from": (0, 80, 1800), "to": (0, 100, 1700)},
                               {"t": S[3], "img": "forecast", "path": "/forecast", "from": focus(B("forecast", "controls"), 60, 1800),
                                "hl": [hl(B("forecast", "controls"), 0.6)]},
                               {"t": S[4], "img": "forecast", "path": "/forecast", "from": focus(B("forecast", "result"), 50, 1800),
                                "hl": [hl(B("forecast", "result"), 0.6)]},
                               {"t": S[5], "img": "forecast", "path": "/forecast", "from": focus(B("forecast", "summary"), 60, 1800),
                                "hl": [hl(B("forecast", "summary"), 0.6)]}]}]
        raise KeyError(sid)

    scenes = []
    for sc in timing["scenes"]:
        t0 = sc["start"]
        S = [s["start"] - t0 for s in sc["sentences"]]
        dur = sc["end"] - t0
        d = {"id": sc["id"], "title": sc["title"], "n": NUMBER[sc["id"]], "dur": dur, "S": S}
        d["segments"] = segs(sc["id"], S, dur)
        for i, s in enumerate(d["segments"]):
            s["t1"] = d["segments"][i + 1]["t0"] if i + 1 < len(d["segments"]) else dur
        scenes.append(d)
    return scenes
