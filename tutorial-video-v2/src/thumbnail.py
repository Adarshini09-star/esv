"""Thumbnail and poster (1920x1080 and 1280x720 PNG): TerraSense title and a real frame of the app's flood replay."""
import json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import render as R
from PIL import Image

cap = json.loads((R.ROOT / "build/capture.json").read_text(encoding="utf-8"))
frames = cap["sequences"]["replay_739"]["frames"]
peak = max(range(len(frames)), key=lambda i: float(frames[i]["level"] or 0))

dst = R.page_bg().copy()
R.waves(dst, 3.0, y0=840, amp=22)
v = R.viewport({"seq": "replay_739", "frames": (peak, peak), "from": (0, 0, 1800)}, 0, 0)
fx, fy, fw = 880, 160, 940
small = v.resize((fw, int(fw * R.VH / R.VW)), Image.LANCZOS)
s, pad = R.shadow((fw, small.height + 40), 20, 30, 90, 16)
R.put(dst, s, fx - pad, fy - pad)
chrome = R.browser_chrome("/replay").resize((fw, int(R.BAR * fw / R.FRAME_W)), Image.LANCZOS)
dst.alpha_composite(chrome, (fx, fy))
dst.alpha_composite(small, (fx, fy + chrome.height))
R.put(dst, R.logo(110), 110, 190)
R.put(dst, R.text_layer("TerraSense", "display", 120, 700, R.INK), 110, 320)
R.put(dst, R.text_layer("Product tutorial", "display", 64, 560, R.FOREST), 114, 470)
R.put(dst, R.text_layer("Recorded floods · river levels · rainfall · flood replay · experimental 24-hour river-level model",
                        "body", 30, 400, R.INK2, 700, 1.3), 116, 566)
R.put(dst, R.chip("guidance"), 116, 700)
out = R.ROOT / "output"; out.mkdir(exist_ok=True)
dst.convert("RGB").save(out / "thumbnail-1920x1080.png")
dst.convert("RGB").resize((1280, 720), Image.LANCZOS).save(out / "thumbnail.png")
print("thumbnail written")
