# TerraSense product tutorial, version 2: production notes

**Made:** 8–9 December 2026, from the running app (production build, local). It replaces the first tutorial, which was recorded before the 24-hour river-level model existed. The first tutorial and its source are unchanged, in `Downloads\terrasense-tutorial*` and `public/tutorial/`.

## Output

| File | What it is | Size | SHA-256 |
|---|---|---:|---|
| `output/terrasense-tutorial-v2.mp4` | Final video, subtitles burnt in. For sharing and presenting | 33,371,508 B | `e8673ba0…dfcffb8` |
| `output/terrasense-tutorial-v2-clean.mp4` | Same video without burnt-in subtitles. For the app, with the VTT track | 33,412,427 B | `50f60c2f…19e4d3` |
| `output/terrasense-tutorial-v2.vtt` | Subtitles for the web (61 cues) | 5,837 B | `60df1aa7…cde2ad6c` |
| `output/terrasense-tutorial-v2.srt` | Subtitles for players and editors | 6,062 B | `cdb551c3…04640d` |
| `output/thumbnail.png` | Thumbnail, 1280×720 | 217,648 B | `d92574ac…f318` |
| `output/thumbnail-1920x1080.png` | Poster image, 1920×1080 | 247,295 B | `085e8858…8198` |

**Format:** 4 min 12.7 s; 1920×1080, 30 fps, H.264 High, yuv420p; AAC-LC stereo, 48 kHz, 192 kb/s; MP4 with `faststart`. Loudness −15.0 LUFS integrated, peak −0.4 dBFS.

## What was checked

| Check | Result |
|---|---|
| Full decode of both MP4s (`ffmpeg -v error -f null`) | No errors |
| Audio length against video length | 252.724 s against 252.733 s |
| Picture against narration (scene boundaries, after rounding to whole frames) | At most 19 ms apart |
| Subtitles | Made from the same sentence timings as the narration; the last cue ends at 4:11.7, inside the video |
| Playback in Chrome and Edge (headless, from file) | Both files play at full rate with audio and seek to 3:20; no media errors |
| Every frame of both replay recordings has a drawn chart | 144 of 144 and 291 of 291 |
| Frames at 0:22, 1:15, 1:52, 2:30, 2:58, 3:25, 3:53 and 4:08 | Looked at: correct pages, labels and subtitles |
| Narration audio | Every sentence: 2.0–3.5 words/s, no pause over 0.65 s, no clipping |

**Not checked by ear.** Nobody has listened to the narration. Listen once before the presentation for mispronunciations, especially "Anandapur", "Odisha", "Kerala" and "TerraSense".

## Content and accuracy

**Sources:**
- Every screen is a real capture of the running app, from `src/capture.mjs`.
- The replay sections play the app's own replay, recorded one reading at a time: the August 2014 flood at Anandapur (event 739-75), and the August 2018 flood at Malakkara, Kerala (event 438-19), which has 4 days without readings.
- The model figures are the model card's (`level_24h_v1`): 0.173 m against 0.182 m, about 5% better, 109 of 124 stations, no better near the warning level.

**How each kind of content is presented:**
- **Historical observations:** labelled "Historical records".
- **The replay:** labelled "Recorded readings · illustration only". The app's disclaimer is on screen, and the narration says the picture is not a flood simulation.
- **The V2 estimator and the 24-hour model:** labelled "Experimental · past dates only". The two are described separately: V2 estimates how far a recorded flood's peak rose above the warning level; the 24-hour model estimates the next morning's 08:00 reading.
- **Live forecasting:** never claimed. The narration says twice that TerraSense is not a warning service, and the closing screen points to the Central Water Commission.
- **Not mentioned:** flood-occurrence prediction and 48-hour prediction, which are not trained.

**Fixed in the app along the way:** the replay chart's date axis showed some dates twice and clipped the last one (`components/platform/replay-charts.tsx`).

## How it was made

| Step | Tool | Script |
|---|---|---|
| Screens and replay recordings | Chrome (installed), driven by Node 22 via the DevTools protocol; 1440×900 at 1.25× scale, light theme | `src/capture.mjs` → `assets/screens/`, `build/capture.json` |
| Narration | Kokoro v1.0 (offline neural voice `af_heart`, speed 0.98) | `src/tts.py`, text in `src/script.json` |
| Pictures | Pillow, 30 fps; the first tutorial's design (palette, fonts, browser frame, river motif, wipes) | `src/render.py`, `src/storyboard.py` |
| Subtitles | From the narration timing | `src/captions.py` |
| Music | Original ambient pad, synthesised (no third-party audio), about 20 dB under the voice and ducked further while it speaks | `src/music.py` |
| Encoding, mixing, subtitle burn-in | ffmpeg 9.1 (gyan.dev essentials build) | `build.sh` |
| Thumbnail | Pillow, using a real replay frame | `src/thumbnail.py` |
| This narration script | From the timing file | `src/narration_doc.py` → `NARRATION_SCRIPT.md` |

**Changes from the first tutorial's source:**
- new script and storyboard;
- captures come from Chrome instead of Playwright;
- a sequence shot type plays the recorded replay;
- positions come from the capture, not hand measurement;
- the narration reuses a sentence's audio unless its spoken text changed;
- the audio is resampled to 48 kHz for browser compatibility.

**Tools,** in `C:\Users\Adarshini\terrasense\video-tools\` (outside the project):

| Tool | Detail |
|---|---|
| `ffmpeg/ffmpeg-9.1-essentials_build/` | From https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip; matches its published SHA-256 |
| `models/kokoro-v1.0.onnx` | SHA-256 `7d5df8ec…36a6c5` |
| `models/voices-v1.0.bin` | SHA-256 `bca610b8…1fbf7d` |
| `venv/` | Python 3.12.6 with kokoro-onnx 0.6.1, onnxruntime 1.32.0, Pillow 13.0.0, numpy 2.5.5, scipy 1.18.1, soundfile 0.14.0 |

The Kokoro files come from https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0. The project publishes no checksums for them, so the values above are as downloaded.

## Rebuild

With the app running locally (API and web app), in Git Bash in `tutorial-video-v2/`:

```bash
BASE=http://localhost:3000 ./build.sh capture   # about 8 minutes; only if the app's pages changed
./build.sh narration                            # only sentences whose spoken text changed
./build.sh scenes                               # about 15 minutes with the laptop awake
./build.sh assemble                             # about 4 minutes
```

Edit `src/script.json` to change what is said, and `src/storyboard.py` to change what is shown. `ONLY=overview node src/capture.mjs <url>` re-captures one page.

**Not included in deployments:** `.dockerignore` excludes this folder. Only the copies described in `EMBEDDING.md` go into `public/`.
