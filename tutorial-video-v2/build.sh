#!/usr/bin/env bash
# Build the TerraSense tutorial, version 2, from source (Git Bash on Windows, or any bash). See VIDEO_PRODUCTION_NOTES.md.
#   ./build.sh            narration -> scenes -> captions, music, mix, both MP4s, thumbnail (not capture)
#   ./build.sh capture    new screenshots from the running app (BASE, default http://localhost:3000)
#   ./build.sh narration | scenes | assemble
set -euo pipefail
cd "$(dirname "$0")"
TOOLS=${TOOLS:-../../video-tools}
PY=${PY:-$TOOLS/venv/Scripts/python.exe}
export FFMPEG=${FFMPEG:-$(ls -d $TOOLS/ffmpeg/*/bin 2>/dev/null | head -1)/ffmpeg.exe}
command -v cygpath >/dev/null && FFMPEG=$(cygpath -w "$FFMPEG") && export FFMPEG   # Python on Windows needs a Windows path
FFPROBE="${FFMPEG%ffmpeg.exe}ffprobe.exe"
KOKORO_MODEL=${KOKORO_MODEL:-$TOOLS/models/kokoro-v1.0.onnx}; command -v cygpath >/dev/null && KOKORO_MODEL=$(cygpath -w "$KOKORO_MODEL")
KOKORO_VOICES=${KOKORO_VOICES:-$TOOLS/models/voices-v1.0.bin}; command -v cygpath >/dev/null && KOKORO_VOICES=$(cygpath -w "$KOKORO_VOICES")
export PYTHONUTF8=1
step=${1:-all}

if [[ $step == capture ]]; then
  node src/capture.mjs "${BASE:-http://localhost:3000}"
fi
if [[ $step == all || $step == narration ]]; then
  "$PY" src/tts.py --model "$KOKORO_MODEL" --voices "$KOKORO_VOICES"     # audio/narration.wav + build/timing.json
fi
if [[ $step == all || $step == scenes ]]; then
  "$PY" src/render.py                                                     # build/scenes/NN_<id>.mp4
fi
if [[ $step == all || $step == assemble ]]; then
  DUR=$("$PY" -c "import json;print(json.load(open('build/timing.json'))['duration'])")
  "$PY" src/captions.py                                                   # output/*.srt, *.vtt, build/captions.ass
  "$PY" src/music.py "$DUR"                                               # audio/music.wav
  "$PY" src/thumbnail.py                                                  # output/thumbnail*.png
  ls build/scenes/*.mp4 | grep -v part | sort | sed "s#^build/scenes/#file '#;s#\$#'#" > build/scenes/concat.txt
  "$FFMPEG" -y -loglevel error -f concat -safe 0 -i build/scenes/concat.txt -c copy build/video.mp4
  # voice at -16 LUFS; music about 20 dB lower and ducked further while the voice speaks
  "$FFMPEG" -y -loglevel error -i audio/narration.wav -i audio/music.wav -filter_complex \
    "[0:a]aresample=48000,pan=stereo|c0=c0|c1=c0,loudnorm=I=-16:TP=-1.5:LRA=11[v];[v]asplit=2[vo][sc];\
     [1:a]loudnorm=I=-36:TP=-9[m];[m][sc]sidechaincompress=threshold=0.03:ratio=4:attack=40:release=600[md];\
     [vo][md]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.89,aresample=48000[a]" \
    -map "[a]" -c:a aac -b:a 192k build/mix.m4a
  "$FFMPEG" -y -loglevel error -i build/video.mp4 -i build/mix.m4a -map 0:v -map 1:a -c:v copy -c:a copy -shortest \
    -movflags +faststart output/terrasense-tutorial-v2-clean.part.mp4
  mv -f output/terrasense-tutorial-v2-clean.part.mp4 output/terrasense-tutorial-v2-clean.mp4
  # captioned version: subtitles burnt in (libass, with the bundled Atkinson Hyperlegible font)
  (cd build && "$FFMPEG" -y -loglevel error -i ../output/terrasense-tutorial-v2-clean.mp4 \
    -vf "subtitles=captions.ass:fontsdir=../assets/fonts" -c:v libx264 -preset veryfast -crf 18 -pix_fmt yuv420p \
    -c:a copy -movflags +faststart ../output/terrasense-tutorial-v2.part.mp4)
  mv -f output/terrasense-tutorial-v2.part.mp4 output/terrasense-tutorial-v2.mp4
  "$FFPROBE" -v error -show_entries format=duration:stream=codec_name,width,height,r_frame_rate -of compact output/terrasense-tutorial-v2.mp4
fi
