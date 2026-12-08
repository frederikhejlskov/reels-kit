#!/bin/bash
# Saves one reel, picture and sound, or one sound page's sound (an out
# file ending in .m4a), from the addresses its page loaded
# (tools/cinematic/video-list.js or sound-list.js lists them, then the length).
# The addresses may sit in any text: one per line, or quoted with \n between
# them. Only files as long as the reel are kept: pages load other videos too.
# Usage: .tools/run bash tools/cinematic/fetch.sh <addresses file> <out.mp4>
set -u
list="${1:-}"; out="${2:-}"
if [ ! -s "$list" ] || [ -z "$out" ]; then
  echo "Give a file of video addresses and a file to save: fetch.sh <addresses> <out.mp4>"
  exit 2
fi
case "$out" in
  *.m4a) [ -e "$out" ] && { echo "EXISTS $out"; exit 0; } ;;
esac
len="$(grep -oE 'length [0-9]+(\.[0-9]+)?' "$list" | tail -1 | cut -d' ' -f2)"
if [ -z "$len" ]; then
  echo "No reel length in $list: run video-list.js again"
  exit 2
fi
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
n=0
while IFS= read -r u; do
  n=$((n + 1))
  code="$(curl -sL --proto-redir =http,https --max-time 300 -o "$tmp/$n.mp4" -w '%{http_code}' "$u")"; got=$?
  if [ "$code" = 000 ]; then
    echo "Could not reach Instagram: check the internet connection and try again"
    exit 3
  fi
  if [ "$code" != 200 ]; then
    echo "Address $n was refused ($code): open the reel again and run video-list.js again"
    exit 3
  fi
  if [ "$got" != 0 ]; then
    echo "Address $n stopped before the whole file came: try again"
    exit 3
  fi
done < <(sed 's/\\u0026/\&/g' "$list" | grep -oE 'https?://[A-Za-z0-9._~:/?&=%+-]+' |
  grep -E '\.mp4\?' | sed -E 's/&bytestart=[0-9]+&byteend=[0-9]+//')
[ "$n" -gt 0 ] || { echo "No video addresses in $list"; exit 2; }
has_sound() { [ -n "$(ffprobe -v error -select_streams a:0 -show_entries stream=index -of csv=p=0 "$1")" ]; }
# Within a second of the reel's length (video-list.js rounds it, and a
# picture and its sound end a little apart).
fits() {
  awk -v d="$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$1")" -v l="$len" \
    'BEGIN { exit !(d != "" && d + 0 > 0 && d - l <= 1 && l - d <= 1) }'
}
case "$out" in
  *.m4a)
    [ -e "$out" ] && { echo "EXISTS $out"; exit 0; }
    snd=""
    for i in $(seq 1 "$n"); do
      if has_sound "$tmp/$i.mp4" && fits "$tmp/$i.mp4"; then snd="$tmp/$i.mp4"; break; fi
    done
    if [ -z "$snd" ]; then
      echo "None of the sounds is as long as the page says ($len s): open the page again and run sound-list.js again"
      exit 3
    fi
    c="$(ffprobe -v error -select_streams a:0 -show_entries stream=codec_name -of csv=p=0 "$snd")"
    if [ "$c" = aac ]; then aopt=(-c:a copy); else aopt=(-c:a aac -b:a 192k); fi
    ffmpeg -v error -y -i "$snd" -map 0:a:0 -vn "${aopt[@]}" "$tmp/sound.m4a" &&
      mkdir -p "$(dirname "$out")" || { echo "Could not save $out"; exit 3; }
    # Stage on the destination filesystem, then link without replacing a file
    # created while the sound was downloading.
    staged="$(mktemp "$(dirname "$out")/.sound.XXXXXXXX")" || { echo "Could not save $out"; exit 3; }
    trap 'rm -f "$staged"; rm -rf "$tmp"' EXIT
    cp "$tmp/sound.m4a" "$staged" || { echo "Could not save $out"; exit 3; }
    chmod 644 "$staged" || { echo "Could not save $out"; exit 3; }
    if ! ln "$staged" "$out" 2>/dev/null; then
      [ -e "$out" ] && { echo "EXISTS $out"; exit 0; }
      echo "Could not save $out"; exit 3
    fi
    echo "saved $out (sound, $len s)"
    exit 0 ;;
esac
pic=""; most=0; size=""; any=""
for i in $(seq 1 "$n"); do
  wh="$(ffprobe -v error -select_streams V:0 -show_entries stream=width,height -of csv=p=0:s=x "$tmp/$i.mp4")"
  [ -n "$wh" ] || continue
  any=1
  fits "$tmp/$i.mp4" || continue
  px=$(( ${wh%x*} * ${wh#*x} ))
  if [ "$px" -gt "$most" ]; then pic="$tmp/$i.mp4"; most="$px"; size="$wh"; fi
done
[ -n "$any" ] || { echo "None of the addresses held a picture"; exit 3; }
if [ -z "$pic" ]; then
  echo "None of the videos is as long as the reel ($len s): open the reel again and run video-list.js again"
  exit 3
fi
snd=""
if has_sound "$pic"; then snd="$pic"
else
  for i in $(seq 1 "$n"); do
    if has_sound "$tmp/$i.mp4" && fits "$tmp/$i.mp4"; then snd="$tmp/$i.mp4"; break; fi
  done
fi
# Join in the temporary folder first, so a stopped save never leaves a
# broken file where a saved reel belongs.
if [ -n "$snd" ] && [ "$snd" != "$pic" ]; then
  ffmpeg -v error -y -i "$pic" -i "$snd" -map 0:V:0 -map 1:a:0 -c copy "$tmp/joined.mp4"
else
  ffmpeg -v error -y -i "$pic" -map 0:V:0 -map '0:a:0?' -c copy "$tmp/joined.mp4"
fi && mkdir -p "$(dirname "$out")" && mv -f "$tmp/joined.mp4" "$out" ||
  { echo "Could not save $out"; exit 3; }
echo "saved $out ($size, $([ -n "$snd" ] && echo with || echo no) sound)"
