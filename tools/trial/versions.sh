#!/usr/bin/env bash
set -eu
if [ "$#" -ne 3 ] || [ "$1" != zoom ]; then
  echo 'Use: versions.sh zoom <reel.mp4> <out.mp4>' >&2
  exit 1
fi
input=$2
output=$3
if [ -e "$output" ] || [ -L "$output" ]; then
  echo "EXISTS $output"
  exit 1
fi
info=$(ffprobe -v error -select_streams v:0 \
  -show_entries stream=width,height,color_space,color_transfer,color_primaries \
  -of default=noprint_wrappers=1 "$input")
width=$(printf '%s\n' "$info" | sed -n 's/^width=//p')
height=$(printf '%s\n' "$info" | sed -n 's/^height=//p')
[ -n "$width" ] && [ -n "$height" ] || { echo 'No video found' >&2; exit 1; }
tag() {
  value=$(printf '%s\n' "$info" | sed -n "s/^$1=//p")
  case "$value" in ''|unknown|unspecified) value=bt709 ;; esac
  printf '%s' "$value"
}
space=$(tag color_space)
transfer=$(tag color_transfer)
primaries=$(tag color_primaries)
dir=$(dirname "$output")
tmp=$(mktemp "$dir/.trial-XXXXXX")
trap 'rm -f "$tmp"' EXIT
ffmpeg -v error -y -i "$input" -map 0:v:0 -map '0:a?' \
  -vf "crop=trunc(iw/1.05/2)*2:trunc(ih/1.05/2)*2,scale=$width:$height:flags=lanczos" \
  -c:v libx264 -profile:v high -crf 17 -pix_fmt yuv420p -c:a copy \
  -colorspace "$space" -color_trc "$transfer" -color_primaries "$primaries" \
  -movflags +faststart -f mp4 "$tmp"
if ! ln "$tmp" "$output" 2>/dev/null; then
  if [ -e "$output" ] || [ -L "$output" ]; then
    echo "EXISTS $output"
  else
    echo "Could not save $output" >&2
  fi
  exit 1
fi
echo "saved $output"
