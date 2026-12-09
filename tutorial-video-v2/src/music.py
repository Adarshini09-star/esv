"""Original ambient background music, synthesised here (no third-party recording, so no licensing question).

Slow pad chords (Cmaj9 - Am9 - Fmaj9 - G6/9, 8 s each) with a soft high arpeggio, gentle swells, fade in and out.
python src/music.py <seconds>  -> audio/music.wav (48 kHz stereo; mixed low under the voice by build.sh)
"""
import sys, pathlib
import numpy as np
import soundfile as sf

ROOT = pathlib.Path(__file__).resolve().parents[1]
SR = 48000


def note(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def main(dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    L = np.zeros(n); R = np.zeros(n)
    chords = [[48, 55, 64, 67, 71, 74], [45, 52, 60, 64, 67, 71], [41, 48, 57, 60, 64, 67], [43, 50, 59, 62, 64, 69]]
    bar = 8.0
    rng = np.random.default_rng(7)
    for start in np.arange(0, dur + bar, bar):
        ch = chords[int(start / bar) % 4]
        a, b = int(max(0, start - 1.5) * SR), int(min(dur, start + bar + 2.5) * SR)
        if a >= n:
            break
        tt = t[a:b] - (start - 1.5)
        env = np.clip(tt / 2.5, 0, 1) * np.clip((bar + 4.0 - tt) / 2.5, 0, 1)
        for i, m in enumerate(ch):
            f = note(m)
            det = 1 + 0.0015 * (i - 2.5)
            v = (np.sin(2 * np.pi * f * det * tt) + 0.35 * np.sin(2 * np.pi * 2 * f * tt + 0.3) + 0.12 * np.sin(2 * np.pi * 3 * f * tt))
            v *= env * (0.55 if m < 50 else 0.32)
            pan = 0.5 + 0.35 * np.sin(i * 1.7)
            L[a:b] += v * (1 - pan); R[a:b] += v * pan
        # arpeggio: soft plucks, one every 1 s
        for k in range(8):
            ts = start + k * 1.0 + 0.5
            if ts >= dur - 1:
                break
            m = ch[2 + (k * 3) % 4] + 12
            a2, b2 = int(ts * SR), int(min(dur, ts + 2.2) * SR)
            t2 = t[a2:b2] - ts
            v = np.sin(2 * np.pi * note(m) * t2) * np.exp(-t2 * 2.2) * 0.22 * (1 - np.exp(-t2 * 60))
            pan = rng.uniform(0.25, 0.75)
            L[a2:b2] += v * (1 - pan); R[a2:b2] += v * pan
    sw = 0.85 + 0.15 * np.sin(2 * np.pi * t / 23.0)                       # slow swell
    fade = np.clip(t / 3.0, 0, 1) * np.clip((dur - t) / 5.0, 0, 1)
    y = np.stack([L, R], 1) * (sw * fade)[:, None]
    # gentle low-pass (one-pole) to keep it warm and out of the voice's way
    from scipy.signal import lfilter
    y = lfilter([0.08], [1, -0.92], y, axis=0)
    y /= np.abs(y).max() + 1e-9
    sf.write(ROOT / "audio/music.wav", (y * 0.8).astype(np.float32), SR)
    print(f"music {dur:.1f} s")


if __name__ == "__main__":
    main(float(sys.argv[1]))
