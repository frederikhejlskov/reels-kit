#!/bin/bash
# Saves the video at a link into a folder of this Reels folder, as a file
# the Mac's apps play: Instagram, TikTok, YouTube, a Dropbox or Google
# Drive share link and most other sites.
#   .tools/run bash tools/fetch-video.sh <link> <folder> <name>
#   .tools/run bash tools/fetch-video.sh --sound <link> <folder> <name>
#     saves the sound only, as <name>.m4a
#   .tools/run bash tools/fetch-video.sh --find "<song and artist>"
#     lists up to five YouTube videos: link, seconds, title | channel
#   .tools/run bash tools/fetch-video.sh --update
# The download tool (yt-dlp) lives in .tools/yt-dlp. Sites change often,
# so it is updated to the newest release that has been out a day, at most
# once an hour, before a download; when that fails the installed one runs.
set -u
KIT="$(cd "$(dirname "$0")/.." && pwd -P)" || exit 1
REELS="$(cd "${REELS_DIR:-$KIT}" && pwd -P)" || exit 1
TOOLS="$REELS/.tools"
Y="$TOOLS/yt-dlp"
UV_LOG="$TOOLS/yt-dlp.log"
PKG='yt-dlp[default,curl-cffi]'
export UV_PYTHON_PREFERENCE=only-managed UV_PYTHON_INSTALL_DIR="$TOOLS/python" UV_CACHE_DIR="$TOOLS/cache"
cutoff() { date -u -v-1d +%Y-%m-%dT%H:%M:%SZ; }
works() { [ -x "$Y/bin/yt-dlp" ] && "$Y/bin/yt-dlp" --version >/dev/null 2>&1; }
swap() {
  local new="$TOOLS/yt-dlp.new"
  rm -rf "$Y.old"
  if [ -e "$Y" ]; then mv "$Y" "$Y.old" || return 1; fi
  if mv "$new" "$Y"; then
    rm -rf "$Y.old"
    return 0
  fi
  [ -e "$Y.old" ] && mv "$Y.old" "$Y"
  return 1
}
install() {
  local new="$TOOLS/yt-dlp.new"
  rm -rf "$new"
  : > "$UV_LOG"
  uv venv -q --no-config --relocatable --python 3.12.13 "$new" >>"$UV_LOG" 2>&1 &&
    VIRTUAL_ENV="$new" uv pip install -q --no-config --exclude-newer "$(cutoff)" "$PKG" >>"$UV_LOG" 2>&1 &&
    "$new/bin/yt-dlp" --version >/dev/null 2>&1 && swap && touch "$Y/.updated" ||
    { rm -rf "$new"; return 1; }
}
update() { # 0 when a working tool is there afterwards
  works || { install; return; }
  [ -n "$(find "$Y/.updated" -mmin -60 2>/dev/null)" ] && return 0
  # Upgrade a copy and swap it in only when it runs: a failed or cut-off
  # upgrade never touches the working one.
  local new="$TOOLS/yt-dlp.new"
  rm -rf "$new"
  : > "$UV_LOG"
  cp -R "$Y" "$new" &&
    VIRTUAL_ENV="$new" uv pip install -q --no-config --upgrade --exclude-newer "$(cutoff)" "$PKG" >>"$UV_LOG" 2>&1 &&
    "$new/bin/yt-dlp" --version >/dev/null 2>&1 && swap ||
    { rm -rf "$new"; [ -e "$Y" ] || mv "$Y.old" "$Y" 2>/dev/null; }
  touch "$Y/.updated" 2>/dev/null
  works
}
clean_line() { LC_ALL=C tr -d '[:cntrl:]' | LC_ALL=en_US.UTF-8 cut -c 1-200 2>/dev/null; }
process_start() { LC_ALL=C TZ=UTC ps -o lstart= -p "$1" 2>/dev/null; }
# This mode is called only under lockf. Recheck the stamp after waiting.
if [ "${1:-}" = --locked-update ]; then
  [ -d "$Y" ] || { [ -d "$Y.old" ] && mv "$Y.old" "$Y"; }
  rm -rf "$Y.new" "$Y.old"
  active=0
  for old in "$TOOLS"/fetch.*; do
    [ -d "$old" ] && [ -f "$old/owner" ] || continue
    owner="$(cat "$old/owner" 2>/dev/null)"
    case "$owner" in ''|*[!0-9]*) continue ;; esac
    recorded="$(cat "$old/started" 2>/dev/null)"
    current="$(process_start "$owner")"
    if [ -n "$recorded" ] && [ "$recorded" = "$current" ] && kill -0 "$owner" 2>/dev/null; then
      active=1
    else
      rm -rf "$old"
    fi
  done
  if [ "$active" -eq 1 ] && ! works; then
    echo "INSTALL the download tool could not be installed: download tool is in use and cannot run"
    exit 3
  fi
  if [ "$active" -eq 1 ] && [ "${2:-}" = --wait-active ] &&
    [ -z "$(find "$Y/.updated" -mmin -60 2>/dev/null)" ]; then
    exit 10
  fi
  if [ "$active" -eq 0 ] && ! update 2>/dev/null; then
    detail="$(tail -n 1 "$UV_LOG" 2>/dev/null | clean_line)"
    echo "INSTALL the download tool could not be installed: ${detail:-unknown error}"
    exit 3
  fi
  if [ "${2:-}" = --download ]; then
    tmp="$(mktemp -d "$TOOLS/fetch.XXXXXX" 2>/dev/null)" || { echo "FAILED could not make a temporary folder"; exit 1; }
    started="$(process_start "$3")"
    [ -n "$started" ] && printf '%s\n' "$3" > "$tmp/owner" && printf '%s\n' "$started" > "$tmp/started" || { rm -rf "$tmp"; echo "FAILED could not register the download"; exit 1; }
    echo "$tmp"
  fi
  exit 0
fi
locked_update() {
  local result rc timeout="$1"
  shift
  result="$(/usr/bin/lockf -k -t "$timeout" "$TOOLS/yt-dlp.lock" /bin/bash "$KIT/tools/fetch-video.sh" --locked-update "$@" 2>/dev/null)"
  rc=$?
  if [ "$rc" -ne 0 ]; then
    [ "$rc" -eq 10 ] && return 10
    [ "$rc" -eq 75 ] && [ -z "$result" ] && return 11
    echo "${result:-INSTALL the download tool could not be installed: could not lock the download tool}"
    [ "$rc" -eq 1 ] && return 1
    return 3
  fi
  [ -z "$result" ] || printf '%s\n' "$result"
}
if [ "${1:-}" = --update ]; then
  [ "$#" -eq 1 ] || { echo "Usage: fetch-video.sh --update"; exit 2; }
  busy() {
    if works; then
      echo "BUSY the download tool is in use; the working tool is kept"
    else
      echo "BUSY the download tool is in use; try again when it is free"
    fi
  }
  deadline=$((SECONDS + 900))
  while :; do
    remaining=$((deadline - SECONDS))
    [ "$remaining" -gt 0 ] || { busy; exit 3; }
    locked_update "$remaining" --wait-active && break
    rc=$?
    [ "$rc" -eq 11 ] && { busy; exit 3; }
    [ "$rc" -eq 10 ] || exit "$rc"
    [ "$SECONDS" -lt "$deadline" ] || { busy; exit 3; }
    sleep 1
  done
  exit 0
fi
mode=video
case "${1:-}" in --sound) mode=sound; shift ;; --find) mode=find; shift ;; esac
if [ "$mode" = find ]; then
  [ "$#" -eq 1 ] || { echo 'Usage: fetch-video.sh --find "<song and artist>"'; exit 2; }
  words="$1"
  if [ -z "$words" ] || [ "${#words}" -gt 200 ] ||
    [ "$words" != "$(printf '%s' "$words" | LC_ALL=C tr -d '[:cntrl:]')" ]; then
    echo "Give the song and artist in one line of at most 200 characters"; exit 2
  fi
else
[ "$#" -eq 3 ] || { echo "Usage: fetch-video.sh [--sound] <link> <folder> <name>"; exit 2; }
link="$1" dir="$2" name="$3"
case "$link" in https://*|http://*) ;; *) echo "That is not a link: give one that starts with https://"; exit 2 ;; esac
case "$link" in *[[:space:][:cntrl:]]*) echo "The link has spaces or hidden characters: copy it again"; exit 2 ;; esac
case "/$dir/" in /|//*|*/../*|*/./*) echo "Give a folder inside the Reels folder, such as setup/references"; exit 2 ;; esac
[ "$dir" = "$(printf '%s' "$dir" | tr -d '[:cntrl:]')" ] || { echo "Give a folder inside the Reels folder, such as setup/references"; exit 2; }
[[ "$name" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$ ]] || { echo "Give a name of letters, digits, dots, dashes or underscores"; exit 2; }
parent="$REELS/$dir"
while [ ! -e "$parent" ]; do
  [ -L "$parent" ] && { echo "Give a folder inside the Reels folder, such as setup/references"; exit 2; }
  parent="${parent%/*}"
done
abs="$(cd -P "$parent" 2>/dev/null && pwd -P)" || { echo "FAILED could not make the folder $dir"; exit 1; }
case "$abs/" in "$REELS"/|"$REELS"/*) ;; *) echo "Give a folder inside the Reels folder, such as setup/references"; exit 2 ;; esac
mkdir -p "$REELS/$dir" 2>/dev/null && abs="$(cd -P "$REELS/$dir" && pwd -P)" || { echo "FAILED could not make the folder $dir"; exit 1; }
case "$abs/" in "$REELS"/*) ;; *) echo "Give a folder inside the Reels folder, such as setup/references"; exit 2 ;; esac
exts='mp4 mov m4v'; [ "$mode" = sound ] && exts=m4a
for e in $exts; do
  [ -e "$abs/$name.$e" ] && { echo "EXISTS $dir/$name.$e"; exit 0; }
done
fi
tmp="$(locked_update 900 --download "$$")" || {
  rc=$?
  if [ "$rc" -eq 11 ]; then
    echo "BUSY the download tool is updating; try again when it is free"
    exit 3
  else
    echo "$tmp"; exit "$rc"
  fi
}
trap 'rm -rf "$tmp"' EXIT
report_error() {
  err="$(grep 'ERROR' "$tmp/log" | tail -n 1)"; [ -n "$err" ] || err="$(tail -n 1 "$tmp/log")"
  if printf '%s\n' "$err" | LC_ALL=C grep -qiE '(^|[^[:alpha:]])age([^[:alpha:]]|$)'; then
    site="$(sed -n 's/.*ERROR: \[\([A-Za-z]*\)\].*/\1/p' <<<"$err")"; echo "LOGIN ${site:-the site} asks to log in for this video"; exit 4
  fi
  case "$err" in
    *'login required'*|*'rate-limit'*|*'log in'*|*'Sign in'*|*'cookies'*|*'available to everyone'*|*'certain audiences'*|*[Rr][Ee][Ss][Tt][Rr][Ii][Cc][Tt][Ee][Dd]*|*'inappropriate for some users'*)
      site="$(sed -n 's/.*ERROR: \[\([A-Za-z]*\)\].*/\1/p' <<<"$err")"; echo "LOGIN ${site:-the site} asks to log in for this video"; exit 4 ;;
    *'Unsupported URL'*) echo "UNSUPPORTED this link is not a video the tool can save"; exit 5 ;;
    *'No video formats'*) echo "NOVIDEO the link has no video"; exit 7 ;;
    *rivate*|*navailable*|*'not exist'*|*'removed'*|*'deleted'*|*'404'*) echo "GONE this video is private or deleted"; exit 6 ;;
    *'Unable to download'*|*'timed out'*|*'nodename'*|*'Connection'*|*'Network'*) echo "NET no internet connection, or the site did not answer"; exit 3 ;;
    *) detail="$(printf '%s' "${err#*ERROR: }" | clean_line)"; echo "FAILED $detail"; exit 1 ;;
  esac
}
if [ "$mode" = find ]; then
  "$Y/bin/yt-dlp" --ignore-config --no-plugin-dirs --js-runtimes node \
      --flat-playlist --print $'%(id)s\t%(duration)s\t%(channel)s\t%(title)s' \
      --socket-timeout 30 --retries 3 --sleep-requests 1 \
      -- "ytsearch5:$words" > "$tmp/list" 2> "$tmp/log" || report_error
  n=0
  while IFS= read -r row; do
    tab=$'\t'
    case "$row" in *"$tab"*) ;; *) continue ;; esac
    id=${row%%"$tab"*}; row=${row#*"$tab"}
    case "$row" in *"$tab"*) ;; *) continue ;; esac
    secs=${row%%"$tab"*}; row=${row#*"$tab"}
    case "$row" in *"$tab"*) ;; *) continue ;; esac
    channel=${row%%"$tab"*}; title=${row#*"$tab"}
    [[ "$id" =~ ^[A-Za-z0-9_-]{11}$ ]] || continue
    [[ "$secs" =~ ^[0-9]+(\.[0-9]+)?$ ]] && secs="${secs%.*}" || secs='?'
    printf 'https://www.youtube.com/watch?v=%s %s s %s | %s\n' "$id" "$secs" \
      "$(printf '%s' "$title" | clean_line)" "$(printf '%s' "$channel" | clean_line)"
    n=$((n + 1))
    [ "$n" -lt 5 ] || break
  done < "$tmp/list"
  [ "$n" -gt 0 ] || { echo "NONE no song found for those words"; exit 5; }
  exit 0
fi
# Check the link before downloading, so a collection cannot pick one video.
if ! "$Y/bin/yt-dlp" --ignore-config --no-plugin-dirs --js-runtimes node \
    --no-playlist --flat-playlist --print '%(id)s %(live_status)s' --socket-timeout 30 \
    --retries 3 --sleep-requests 1 -- "$link" > "$tmp/list" 2> "$tmp/log"; then
  report_error
fi
[ "$(wc -l < "$tmp/list" | tr -d ' ')" -le 1 ] || {
  echo "MULTIPLE open the one video you want and paste its own link"; exit 2;
}
if grep -q ' is_live$' "$tmp/list"; then
  echo "LIVE live streams cannot be saved"; exit 7
fi
# Percent signs in the folder are literal, not yt-dlp template fields.
template="${tmp//%/%%}/v.%(ext)s"
if [ "$mode" = sound ]; then
  pick=(-f 'bestaudio[ext=m4a]/bestaudio/best')
else
  pick=(-S 'res:1080,vcodec:h264,acodec:m4a' --merge-output-format mp4)
fi
download_rc=0
"$Y/bin/yt-dlp" --ignore-config --no-plugin-dirs --js-runtimes node \
    --no-playlist --no-progress --socket-timeout 30 --retries 3 \
    --sleep-requests 1 --match-filter '!is_live' --max-filesize 4G \
    "${pick[@]}" \
    -o "$template" -- "$link" > "$tmp/log" 2>&1 || download_rc=$?
if grep -qiE 'larger than max-filesize|exceeds max.filesize' "$tmp/log"; then
  echo "TOO LARGE this video is over 4 GB"; exit 7
fi
if grep -Fq 'does not pass filter (!is_live)' "$tmp/log"; then
  echo "LIVE live streams cannot be saved"; exit 7
fi
[ "$download_rc" -eq 0 ] || report_error
f=''; for c in "$tmp"/v.*; do [ -f "$c" ] && f="$c"; done
# Puts the finished file in place with a hard link, which fails when a file
# of that name exists, so nothing of the creator's is ever replaced.
save() {
  out="$abs/$name.${1##*.}"
  ln "$1" "$out" 2>/dev/null || { [ -e "$out" ] && { echo "EXISTS $dir/$name.${1##*.}"; exit 0; }; echo "FAILED could not save the file in $dir"; exit 1; }
  echo "saved $dir/$(basename "$out")"
  exit 0
}
if [ "$mode" = sound ]; then
  [ -n "$f" ] || { echo "FAILED the download left no file"; exit 1; }
  acodec="$(ffprobe -v error -protocol_whitelist file -select_streams a:0 -show_entries stream=codec_name -of csv=p=0 "$f" 2>/dev/null | head -n 1)"
  [ -n "$acodec" ] || { echo "NOSOUND the link has no sound"; exit 7; }
  case "$acodec" in aac|alac) aopt=(-c:a copy) ;; *) aopt=(-c:a aac -b:a 192k) ;; esac
  res="$tmp/result.m4a"
  ffmpeg -v error -protocol_whitelist file -i "$f" -map 0:a:0 -vn "${aopt[@]}" \
    -movflags +faststart "$res" 2>/dev/null && [ -s "$res" ] ||
    { echo "FAILED could not make a sound file the Mac plays"; exit 1; }
  save "$res"
fi
ext="$(printf '%s' "${f##*.}" | tr '[:upper:]' '[:lower:]')"
case "$ext" in mp4|mov|m4v|webm|mkv) ;; *) echo "UNSUPPORTED this link is not a video the tool can save"; exit 5 ;; esac
probe() { ffprobe -v error -protocol_whitelist file -select_streams "$1:0" -show_entries "stream=$2" -of csv=p=0 "$f" 2>/dev/null | head -n 1; }
codec="$(probe v codec_name)"; tag="$(probe v codec_tag_string)"; acodec="$(probe a codec_name)"
[ -n "$codec" ] || { echo "NOVIDEO the link has no video"; exit 7; }
# Audio the Mac plays as is; anything else becomes AAC.
case "${acodec:-none}:$ext" in
  aac:*|alac:*|mp3:*|none:*|pcm_*:mov) aopt=(-c:a copy) ;;
  *) aopt=(-c:a aac -b:a 192k) ;;
esac
# Everything is made in the temp folder, then put in place by save.
res="$tmp/result.$ext"
case "$codec:$ext:$tag:${aopt[1]}" in
  h264:mp4:*:copy|h264:m4v:*:copy|h264:mov:*:copy|hevc:mp4:hvc1:copy|hevc:m4v:hvc1:copy|hevc:mov:hvc1:copy|prores:mov:*:copy)
    mv "$f" "$res" 2>/dev/null ;;
  h264:*|hevc:*|prores:*) res="$tmp/result.mp4"; [ "$codec" = prores ] && res="$tmp/result.mov"
    ffmpeg -v error -protocol_whitelist file -i "$f" -map 0:v:0 -map '0:a:0?' -c:v copy "${aopt[@]}" \
      $([ "$codec" = hevc ] && echo -tag:v hvc1) -movflags +faststart "$res" 2>/dev/null ;;
  *) res="$tmp/result.mp4"
    ffmpeg -v error -protocol_whitelist file -i "$f" -map 0:v:0 -map '0:a:0?' -c:v h264_videotoolbox -q:v 55 \
      -c:a aac -b:a 192k -movflags +faststart "$res" 2>/dev/null ;;
esac && [ -s "$res" ] || { echo "FAILED could not make a file the Mac plays"; exit 1; }
save "$res"
