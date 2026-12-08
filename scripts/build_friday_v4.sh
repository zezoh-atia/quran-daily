#!/usr/bin/env bash
# build_friday_v4.sh
# Weekly Friday video: "الجُمُعَة" + date card over real footage of Al-Masjid an-Nabawi,
# with the owner's approved 30.2 s audio (praise + short salawat).
# Vertical 1080x1920, 30 fps, h264 + aac, 30.19 s.
#
# Usage:
#   ./build_friday_v4.sh [outdir]
#
# Environment overrides (all optional):
#   AUDIO=/path/friday-audio-master.m4a   approved audio master (default: ./assets/friday-audio-master.m4a)
#   CACHE=/path/to/clip-cache             where the three source clips live (default: ./assets/clips)
#   DATE_OVERRIDE="11/12/2026"            pin the card date instead of computing the next Friday
#   FONT_AR=/path/font.ttf                Arabic title font   (default: Noto Naskh Arabic Bold)
#   FONT_NUM=/path/font.ttf               date font           (default: DejaVu Sans Bold)
#   CRF=23 MAXRATE=4200k BUFSIZE=8400k    encoder settings   (these are the v4 web settings, 16.8 MB)
#
# Requires: ffmpeg with libx264 + libfreetype + libharfbuzz (drawtext Arabic shaping),
#           curl, python3 (stdlib only, for the date), coreutils.
#
# Licence of the footage: Pixabay Content License, no attribution required.
# Source pages and what each clip shows are listed in MANIFEST.md.

set -euo pipefail

OUTDIR="${1:-./out}"
AUDIO="${AUDIO:-./assets/friday-audio-master.m4a}"
CACHE="${CACHE:-./assets/clips}"
CRF="${CRF:-23}"
MAXRATE="${MAXRATE:-4200k}"
BUFSIZE="${BUFSIZE:-8400k}"

FONT_AR="${FONT_AR:-/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf}"
FONT_NUM="${FONT_NUM:-/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf}"

# --- the three source clips (1920x1080 each) --------------------------------
URL_A="https://cdn.pixabay.com/video/2022/03/30/112360-694236351_large.mp4"
SHA_A="005dc6036cefda7d6ed31d87007863f3d6de8b48da23bd1e11963abbee49db24"
URL_B="https://cdn.pixabay.com/video/2024/01/26/198164-906869460_large.mp4"
SHA_B="69e321ed51b5710d96eb46b266954738fb78bdd9768ca1336928c8f6da3f4146"
URL_C="https://cdn.pixabay.com/video/2024/01/26/198163-906869458_large.mp4"
SHA_C="78062bca04f72bc511ce766c8264d85d5eb1314bd3fdf7fdca1383b4d237399a"

mkdir -p "$OUTDIR" "$CACHE"

for f in "$FONT_AR" "$FONT_NUM"; do
  [ -f "$f" ] || { echo "missing font: $f" >&2; exit 1; }
done
[ -f "$AUDIO" ] || { echo "missing audio master: $AUDIO" >&2; exit 1; }

# --- fetch clips if absent, verify checksums --------------------------------
fetch() { # url sha path
  local url="$1" sha="$2" path="$3"
  if [ ! -f "$path" ]; then
    echo "downloading $(basename "$path")"
    curl -fsSL --retry 3 -A 'Mozilla/5.0' "$url" -o "$path.part"
    mv "$path.part" "$path"
  fi
  echo "$sha  $path" | sha256sum -c --quiet - || { echo "checksum mismatch: $path" >&2; exit 1; }
}
fetch "$URL_A" "$SHA_A" "$CACHE/clip-a-courtyard.mp4"
fetch "$URL_B" "$SHA_B" "$CACHE/clip-b-aerial-dome.mp4"
fetch "$URL_C" "$SHA_C" "$CACHE/clip-c-aerial-oblique.mp4"

# --- card date: next Friday, Cairo, d/m/yyyy (unpadded, as approved) --------
if [ -n "${DATE_OVERRIDE:-}" ]; then
  CARD_DATE="$DATE_OVERRIDE"
else
  CARD_DATE="$(python3 - <<'PY'
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
now = datetime.now(ZoneInfo("Africa/Cairo"))
days = (4 - now.weekday()) % 7          # 4 = Friday; Thursday night run -> tomorrow
target = now.date() + timedelta(days=days)
print(f"{target.day}/{target.month}/{target.year}")
PY
)"
fi
echo "card date: $CARD_DATE"

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
printf 'الجُمُعَة' > "$WORK/title.txt"
printf '%s' "$CARD_DATE" > "$WORK/date.txt"

# --- soft dark gradient at the top so the card stays legible on bright sky --
ffmpeg -y -hide_banner -loglevel error \
  -f lavfi -i "color=c=black:s=1080x820,format=rgba" \
  -vf "geq=r=0:g=0:b=0:a='255*0.42*pow(1-Y/820,1.35)'" \
  -frames:v 1 "$WORK/grad.png"

# --- render -----------------------------------------------------------------
# Timeline (30.19 s):
#   0.0 -  6.5  clip A  courtyard / minaret, Green Dome behind the wall (crop pans right)
#   6.5 - 14.9  clip B  aerial over the Green Dome and the sliding umbrellas
#  14.9 - 21.8  clip C  oblique aerial rising toward the Green Dome
#  21.8 - 30.2  clip B  closer aerial holding on the Green Dome
#   3 crossfades of 0.6 s, video fades to black from 29.45 s; audio untouched.
ALPHA_TITLE="if(lt(t,0.4),t/0.4,if(lt(t,2.1),1,if(lt(t,2.6),(2.6-t)/0.5,0)))"
ALPHA_DATE="if(lt(t,0.5),0,if(lt(t,0.9),(t-0.5)/0.4,if(lt(t,2.1),1,if(lt(t,2.6),(2.6-t)/0.5,0))))"
GRADE="eq=contrast=1.06:saturation=1.05:brightness=-0.015,unsharp=5:5:0.5:5:5:0.0"

OUT="$OUTDIR/friday-${CARD_DATE//\//-}-v4.mp4"

ffmpeg -y -hide_banner -loglevel error \
  -i "$CACHE/clip-a-courtyard.mp4" \
  -i "$CACHE/clip-b-aerial-dome.mp4" \
  -i "$CACHE/clip-c-aerial-oblique.mp4" \
  -i "$AUDIO" -i "$WORK/grad.png" \
  -filter_complex "\
[0:v]trim=0:6.5,setpts=PTS-STARTPTS,crop=607:1080:'980+30*t':0,scale=1080:1920:flags=lanczos,setsar=1,fps=30,$GRADE[v1];\
[1:v]split=2[s2][s4];\
[s2]trim=2:11,setpts=PTS-STARTPTS,crop=607:1080:800:0,scale=1080:1920:flags=lanczos,setsar=1,fps=30,$GRADE[v2];\
[2:v]trim=12:19.5,setpts=PTS-STARTPTS,crop=607:1080:980:0,scale=1080:1920:flags=lanczos,setsar=1,fps=30,$GRADE[v3];\
[s4]trim=13.5:22.5,setpts=PTS-STARTPTS,crop=607:1080:850:0,scale=1080:1920:flags=lanczos,setsar=1,fps=30,$GRADE[v4];\
[v1][v2]xfade=transition=fade:duration=0.6:offset=5.9[x1];\
[x1][v3]xfade=transition=fade:duration=0.6:offset=14.3[x2];\
[x2][v4]xfade=transition=fade:duration=0.6:offset=21.2[x3];\
[4:v]format=rgba[g];[x3][g]overlay=0:0:eof_action=repeat[xt];\
[xt]drawtext=fontfile=$FONT_AR:textfile=$WORK/title.txt:fontcolor=0xE3D5AC:fontsize=155:x=(w-text_w)/2:y=405:borderw=4:bordercolor=black:shadowx=0:shadowy=4:shadowcolor=black@0.45:alpha='$ALPHA_TITLE':enable='lt(t,2.7)',\
drawtext=fontfile=$FONT_NUM:textfile=$WORK/date.txt:fontcolor=0xE3D5AC:fontsize=68:x=(w-text_w)/2:y=560:borderw=4:bordercolor=black:shadowx=0:shadowy=3:shadowcolor=black@0.45:alpha='$ALPHA_DATE':enable='lt(t,2.7)',\
fade=t=out:st=29.45:d=0.75[vout]" \
  -map "[vout]" -map 3:a \
  -c:v libx264 -preset medium -crf "$CRF" -maxrate "$MAXRATE" -bufsize "$BUFSIZE" \
  -pix_fmt yuv420p -profile:v high -level 4.1 \
  -c:a copy -shortest -movflags +faststart \
  "$OUT"

# --- verify -----------------------------------------------------------------
DUR="$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT")"
python3 - "$DUR" <<'PY'
import sys
d = float(sys.argv[1])
assert 30.0 <= d <= 30.4, f"unexpected duration {d}"
print(f"duration ok: {d:.2f}s")
PY
ffprobe -v error -select_streams a -show_entries stream=codec_name,sample_rate,channels -of csv=p=0 "$OUT"
ffprobe -v error -select_streams v -show_entries stream=width,height,r_frame_rate -of csv=p=0 "$OUT"
sha256sum "$OUT"
echo "built: $OUT"
