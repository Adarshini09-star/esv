"""Narration: one WAV per sentence with Kokoro (offline neural text-to-speech), then the full track and a timing file.

    python src/tts.py --model <kokoro-v1.0.onnx> --voices <voices-v1.0.bin>

A sentence in src/script.json is a string, or {"text": ..., "say": ...}: "say" is spoken (numbers spelled out), "text" is
shown in the subtitles. A sentence WAV is reused while its spoken text is unchanged (the text is stored beside it).
Writes audio/sentences/*.wav, audio/narration.wav (24 kHz mono) and build/timing.json.
"""
import argparse, json, pathlib
import numpy as np
import soundfile as sf

ROOT = pathlib.Path(__file__).resolve().parents[1]
SR = 24000


def parts(s):
    return (s, s) if isinstance(s, str) else (s["text"], s.get("say", s["text"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True); ap.add_argument("--voices", required=True)
    a = ap.parse_args()
    cfg = json.loads((ROOT / "src/script.json").read_text(encoding="utf-8"))
    out = ROOT / "audio/sentences"; out.mkdir(parents=True, exist_ok=True)
    k = None
    track, t, scenes = [], 0.0, []
    gap = np.zeros(int(cfg["sentence_gap_s"] * SR), np.float32)
    for sc in cfg["scenes"]:
        s0 = t
        track.append(np.zeros(int(cfg["scene_lead_s"] * SR), np.float32)); t += cfg["scene_lead_s"]
        sents = []
        for i, s in enumerate(sc["sentences"]):
            text, say = parts(s)
            f = out / f"{sc['id']}_{i:02d}.wav"; said = f.with_suffix(".txt")
            if not f.exists() or not said.exists() or said.read_text(encoding="utf-8") != say:
                if k is None:
                    from kokoro_onnx import Kokoro
                    k = Kokoro(a.model, a.voices)
                y, sr = k.create(say, voice=cfg["voice"], speed=cfg["speed"], lang="en-us")
                assert sr == SR
                y = np.asarray(y, np.float32)
                nz = np.where(np.abs(y) > 0.01)[0]                       # trim leading and trailing silence
                y = y[max(nz[0] - 600, 0): nz[-1] + 1200] if len(nz) else y
                sf.write(f, y, SR); said.write_text(say, encoding="utf-8")
            y, _ = sf.read(f, dtype="float32")
            sents.append({"text": text, "start": round(t, 3), "end": round(t + len(y) / SR, 3)})
            track.append(y); t += len(y) / SR
            if i < len(sc["sentences"]) - 1:
                track.append(gap); t += len(gap) / SR
        track.append(np.zeros(int(cfg["scene_tail_s"] * SR), np.float32)); t += cfg["scene_tail_s"]
        scenes.append({"id": sc["id"], "title": sc["title"], "start": round(s0, 3), "end": round(t, 3), "sentences": sents})
    y = np.concatenate(track)
    y = y / max(1e-6, np.abs(y).max()) * 0.89
    sf.write(ROOT / "audio/narration.wav", y, SR)
    (ROOT / "build").mkdir(exist_ok=True)
    (ROOT / "build/timing.json").write_text(json.dumps({"duration": round(t, 3), "scenes": scenes}, indent=1), encoding="utf-8")
    print(f"narration {t:.1f} s; " + ", ".join(f"{s['id']} {s['end'] - s['start']:.1f}" for s in scenes))


if __name__ == "__main__":
    main()
