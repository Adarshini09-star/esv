# Putting tutorial version 2 into TerraSense

The app already plays a tutorial on the About page (`components/platform/tutorial-video.tsx`), from `public/tutorial/`. Version 2 replaces what that component plays. The first tutorial's files stay where they are.

## 1. Copy the files

From `tutorial-video-v2/output/` to `public/tutorial/`:

| Copy | To |
|---|---|
| `terrasense-tutorial-v2-clean.mp4` | `public/tutorial/terrasense-tutorial-v2.mp4` |
| `terrasense-tutorial-v2.vtt` | `public/tutorial/terrasense-tutorial-v2.en.vtt` |
| `thumbnail-1920x1080.png` | `public/tutorial/terrasense-tutorial-v2-poster.png` |

Use the **clean** MP4 in the app, with the VTT subtitle track. Viewers can then switch subtitles on or off, and screen readers handle them. The version with burnt-in subtitles would show them twice.

```powershell
Copy-Item tutorial-video-v2\output\terrasense-tutorial-v2-clean.mp4 public\tutorial\terrasense-tutorial-v2.mp4
```

```powershell
Copy-Item tutorial-video-v2\output\terrasense-tutorial-v2.vtt public\tutorial\terrasense-tutorial-v2.en.vtt
```

```powershell
Copy-Item tutorial-video-v2\output\thumbnail-1920x1080.png public\tutorial\terrasense-tutorial-v2-poster.png
```

## 2. Point the component at them

In `components/platform/tutorial-video.tsx`:
- change `/tutorial/terrasense-tutorial.mp4` to `/tutorial/terrasense-tutorial-v2.mp4`, and the same for the `.en.vtt` and `-poster.png` paths;
- replace the caption about the old recording with: *A 4-minute tour of TerraSense: recorded floods, stations, analytics, flood replay and the experimental 24-hour river-level model.*

`NEXT_PUBLIC_TUTORIAL_VIDEO_URL` still overrides the MP4's address, for serving it from other storage.

## 3. Check

```powershell
.\node_modules\.bin\tsc --noEmit
```

```powershell
.\.venv\Scripts\python.exe -m pytest tests\unit\test_frontend_static_claims.py -q
```

Then build, open **About & sources**, and play the video with subtitles on.

## Hosting

The clean MP4 is about 33 MB; see `VIDEO_PRODUCTION_NOTES.md` for exact sizes. That is under GitHub's 100 MB file limit and fine as a static file. On a host with stricter limits, put the MP4 in object storage and set `NEXT_PUBLIC_TUTORIAL_VIDEO_URL`. The video is H.264/AAC with `faststart`, so it starts playing before it has fully downloaded.
