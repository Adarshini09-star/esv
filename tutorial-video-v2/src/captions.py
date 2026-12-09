"""Subtitles from the narration timing: SRT, WebVTT (for the in-app <track>) and ASS (burnt into the captioned MP4).

Long sentences are split at word boundaries into cues of at most two lines of ~44 characters; each cue's time is
proportional to its share of the sentence's characters.
"""
import json, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
MAXC = 84


def chunks(text):
    words, out, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > MAXC and cur:
            out.append(cur); cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        out.append(cur)
    if len(out) > 1 and len(out[-1]) < 22:                      # avoid a tiny last cue
        a = (out[-2] + " " + out[-1]).split(); half = len(a) // 2 + 1
        out[-2:] = [" ".join(a[:half]), " ".join(a[half:])]
    return out


def two_lines(c):
    if len(c) <= 44:
        return c
    w = c.split(); best = None
    for i in range(1, len(w)):
        a, b = " ".join(w[:i]), " ".join(w[i:])
        sc = max(len(a), len(b))
        if best is None or sc < best[0]:
            best = (sc, a, b)
    return best[1] + "\n" + best[2]


def ts(t, sep=","):
    h, r = divmod(t, 3600); m, s = divmod(r, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d}{sep}{int(round((s % 1) * 1000)):03d}"


def ass_ts(t):
    h, r = divmod(t, 3600); m, s = divmod(r, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def main():
    tm = json.loads((ROOT / "build/timing.json").read_text(encoding="utf-8"))
    cues = []
    for sc in tm["scenes"]:
        for s in sc["sentences"]:
            parts = chunks(s["text"]); total = sum(len(p) for p in parts)
            t = s["start"]
            for p in parts:
                d = (s["end"] - s["start"]) * len(p) / total
                cues.append((t, t + d, two_lines(p))); t += d
    out = ROOT / "output"; out.mkdir(exist_ok=True)
    srt = "\n".join(f"{i}\n{ts(a)} --> {ts(b)}\n{c}\n" for i, (a, b, c) in enumerate(cues, 1))
    (out / "terrasense-tutorial-v2.srt").write_text(srt, encoding="utf-8")
    vtt = "WEBVTT\n\n" + "\n".join(f"{ts(a, '.')} --> {ts(b, '.')}\n{c}\n" for a, b, c in cues)
    (out / "terrasense-tutorial-v2.vtt").write_text(vtt, encoding="utf-8")
    ass = ["[Script Info]", "ScriptType: v4.00+", "PlayResX: 1920", "PlayResY: 1080", "WrapStyle: 2", "",
           "[V4+ Styles]",
           "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
           "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
           # white text on a 15%-transparent forest-green box (BorderStyle 3), bottom centre
           "Style: Cap,Atkinson Hyperlegible,44,&H00F6F3EA,&H00F6F3EA,&H00313F34,&H00313F34,0,0,0,0,100,100,0,0,4,14,0,2,200,200,46,1",
           "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    for a, b, c in cues:
        ass.append(f"Dialogue: 0,{ass_ts(a)},{ass_ts(b)},Cap,,0,0,0,,{c.replace(chr(10), '\\N')}")
    (ROOT / "build/captions.ass").write_text("\n".join(ass) + "\n", encoding="utf-8")
    print(f"{len(cues)} cues")


if __name__ == "__main__":
    main()
