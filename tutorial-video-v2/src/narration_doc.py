"""Writes NARRATION_SCRIPT.md from build/timing.json and the storyboard (time codes match the video exactly)."""
import json, pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from storyboard import build

tm = json.loads((ROOT / "build/timing.json").read_text(encoding="utf-8"))
cap = json.loads((ROOT / "build/capture.json").read_text(encoding="utf-8"))
scenes = {s["id"]: s for s in build(tm, cap)}
cfg = json.loads((ROOT / "src/script.json").read_text(encoding="utf-8"))
said = {(sc["id"], i): (s if isinstance(s, str) else s.get("say", s["text"])) for sc in cfg["scenes"] for i, s in enumerate(sc["sentences"])}
mmss = lambda t: f"{int(t // 60)}:{t % 60:04.1f}"
SCREEN = {"intro": "Title, the 155 station locations, and four figures: 4,548 recorded floods, 155 stations, 8.1 million river readings, rainfall 1991–2023.",
          "outro": "Summary of the five features, the Central Water Commission notice, and the closing title."}
out = ["# TerraSense product tutorial, version 2: narration script", "",
       f"Duration {mmss(tm['duration'])} (m:ss). Voice: Kokoro `{cfg['voice']}`, speed {cfg['speed']}. Time codes are where each sentence starts in the video.",
       "Where the spoken words differ from the subtitle (numbers spelled out), the spoken form is given under it.", ""]
for sc in tm["scenes"]:
    s = scenes[sc["id"]]
    out += [f"## {s['n']}. {sc['title']} ({mmss(sc['start'])}–{mmss(sc['end'])})", ""]
    seg = s["segments"][0]
    if seg["type"] == "screen":
        pages = []
        for g in s["segments"]:
            for sh in g.get("shots", []):
                p = sh.get("path", g.get("path"))
                if p not in pages: pages.append(p)
        out += ["**On screen:** the real app pages " + ", ".join(f"`{p}`" for p in pages) + ". Label: " + {"existing": "Historical records", "replay": "Recorded readings · illustration only", "experimental": "Experimental · past dates only"}[seg["chip"]] + ".", ""]
    else:
        out += [f"**On screen:** {SCREEN[sc['id']]}", ""]
    out += ["| Time | Narration |", "|---|---|"]
    for i, x in enumerate(sc["sentences"]):
        line = x["text"]
        if said[(sc["id"], i)] != x["text"]:
            line += f"<br>*Spoken:* {said[(sc['id'], i)]}"
        out.append(f"| {mmss(x['start'])} | {line} |")
    out.append("")
(ROOT / "NARRATION_SCRIPT.md").write_text("\n".join(out), encoding="utf-8")
print("NARRATION_SCRIPT.md written")
