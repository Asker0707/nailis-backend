#!/usr/bin/env bash
# Собирает рекламный ролик 1080×1920: видеоряд из съёмок с переходами + слой надписей
# (promo/work/frames, см. render.js) + музыка (если передан файл).
#
#   ./promo/build.sh                       # без музыки
#   MUSIC=~/Загрузки/track.mp3 MUSIC_START=12 ./promo/build.sh
#
# Результат: promo/out/nailis-ad-9x16.mp4 (H.264, 30 к/с, звук AAC, громкость −14 LUFS).
set -euo pipefail
cd "$(dirname "$0")/.."

FPS=30
XF=0.35          # длительность перехода между кадрами
TOTAL=18.5
OUT=promo/out/nailis-ad-9x16.mp4
mkdir -p promo/out

V="scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=$FPS,setsar=1,format=yuv420p"

# источник:начало:длительность — подобраны по контактным листам (promo/work/sheets)
SEGMENTS=(
  "static/images/result_students/IMG_7222.MOV:1.5:3.35"   # миндаль крупно — «крючок»
  "static/videos/lenta/otr_uchen2.mp4:6:3.35"             # Олеся направляет руку с аппаратом
  "static/videos/lenta/otr_uchen1.mp4:50:3.35"            # Олеся рядом с ученицей
  "static/images/result_students/IMG_4168.MOV:3.5:3.85"   # квадрат — базовый курс
  "static/images/result_students/IMG_6178.MOV:3:3.35"     # миндаль нюд — повышение
)

inputs=(); filters=""; i=0
for seg in "${SEGMENTS[@]}"; do
  IFS=: read -r src ss dur <<<"$seg"
  inputs+=(-ss "$ss" -t "$dur" -i "$src")
  filters+="[$i:v]$V[v$i];"
  i=$((i + 1))
done
# финальный экран целиком рисует слой надписей — под ним просто фирменный фон
inputs+=(-f lavfi -t 3.35 -i "color=c=0x311b14:s=1080x1920:r=$FPS")
filters+="[$i:v]format=yuv420p,setsar=1[v$i];"
last=$i

# цепочка переходов
prev="v0"; offset=0
for ((k = 1; k <= last; k++)); do
  IFS=: read -r _ _ dur <<<"${SEGMENTS[$((k - 1))]}"
  offset=$(python3 -c "print(round($offset + $dur - $XF, 3))")
  filters+="[$prev][v$k]xfade=transition=fade:duration=$XF:offset=$offset[x$k];"
  prev="x$k"
done

# слой надписей
frames=(-framerate $FPS -i promo/work/frames/%05d.png)
ov=$((last + 1))
filters+="[$prev][$ov:v]overlay=0:0:format=auto,trim=duration=$TOTAL,fade=t=out:st=$(python3 -c "print($TOTAL-0.25)"):d=0.25,format=yuv420p[vout]"

audio=(); amap=()
if [[ -n "${MUSIC:-}" ]]; then
  ai=$((ov + 1))
  audio=(-ss "${MUSIC_START:-0}" -t "$TOTAL" -i "$MUSIC")
  filters+=";[$ai:a]afade=t=in:d=0.6,afade=t=out:st=$(python3 -c "print($TOTAL-1.2)"):d=1.2,loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
  amap=(-map "[aout]" -c:a aac -b:a 192k)
fi

ffmpeg -v error -y "${inputs[@]}" "${frames[@]}" "${audio[@]}" \
  -filter_complex "$filters" -map "[vout]" "${amap[@]}" \
  -c:v libx264 -preset slow -crf 18 -profile:v high -pix_fmt yuv420p -r $FPS -movflags +faststart \
  -t "$TOTAL" "$OUT"

echo "$(du -h "$OUT" | cut -f1)  $OUT"
