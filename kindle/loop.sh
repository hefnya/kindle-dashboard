#!/bin/sh
# Kindle reflection dashboard loop. Shows the picture GitHub draws every 15 min
# and swaps in the pre-drawn clock every minute. Press the power button to leave.
BASE="https://hefnya.github.io/kindle-dashboard"
DIR=/mnt/us/dashboard
TMP=/tmp/dash
LOG="$DIR/log.txt"
PIDFILE=/tmp/dashboard.pid

FBINK=/mnt/us/libkh/bin/fbink
[ -x "$FBINK" ] || FBINK=/mnt/us/koreader/fbink

log() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> "$LOG"; }
mkdir -p "$DIR/live" "$TMP"
# keep the log small
[ -f "$LOG" ] && [ "$(wc -c < "$LOG")" -gt 200000 ] && tail -n 300 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"

if [ -f "$PIDFILE" ] && kill -0 "$(cat $PIDFILE)" 2>/dev/null; then log "already running"; exit 0; fi
echo $$ > "$PIDFILE"
log "start (fbink: $FBINK)"

restore() {
  log "stop: giving the screen back to the Kindle"
  kill "$WATCH" 2>/dev/null
  lipc-set-prop com.lab126.powerd preventScreenSaver 0 2>/dev/null
  start lab126_gui 2>/dev/null || start framework 2>/dev/null
  rm -f "$PIDFILE"
  exit 0
}
trap restore INT TERM

# take over the screen: stop the Kindle interface drawing over us, stay awake
sleep 6
lipc-set-prop com.lab126.powerd preventScreenSaver 1 2>/dev/null
stop lab126_gui 2>/dev/null || stop framework 2>/dev/null
sleep 3
lipc-set-prop com.lab126.wifid enable 1 2>/dev/null

# leave when the power button is pressed
( lipc-wait-event com.lab126.powerd goingToScreenSaver,goingToSleep,readyToSuspend >/dev/null 2>&1; kill -TERM $$ ) &
WATCH=$!

fetch() {
  rm -rf "$TMP/new" "$TMP/b.tgz"; mkdir -p "$TMP/new"
  if curl -sfL --max-time 30 -o "$TMP/b.tgz" "$BASE/bundle.tar.gz" 2>>"$LOG" \
     || curl -sfkL --max-time 30 -o "$TMP/b.tgz" "$BASE/bundle.tar.gz" 2>>"$LOG" \
     || wget -q -T 30 -O "$TMP/b.tgz" "$BASE/bundle.tar.gz" 2>>"$LOG"; then
    if tar -xzf "$TMP/b.tgz" -C "$TMP/new" 2>>"$LOG" && [ -s "$TMP/new/dash.png" ]; then
      rm -rf "$DIR/live.old"; mv "$DIR/live" "$DIR/live.old" 2>/dev/null
      mv "$TMP/new" "$DIR/live"; rm -rf "$DIR/live.old"
      log "fetched $(grep generated "$DIR/live/manifest.txt")"
      return 0
    fi
  fi
  log "fetch failed"; return 1
}

val() { grep "^$1=" "$DIR/live/manifest.txt" 2>/dev/null | cut -d= -f2; }

draw_dash() {   # full flash refresh of the whole picture
  [ -s "$DIR/live/dash.png" ] && "$FBINK" -q -f -g file="$DIR/live/dash.png" 2>>"$LOG"
}

draw_clock() {  # $1 = 1 for a flash refresh of the clock area
  f="$DIR/live/clock/$(date +%H%M).png"
  x=$(val clock_x); y=$(val clock_y)
  if [ -s "$f" ] && [ -n "$x" ]; then
    if [ "$1" = 1 ]; then "$FBINK" -q -f -g file="$f",x="$x",y="$y" 2>>"$LOG"
    else "$FBINK" -q -g file="$f",x="$x",y="$y" 2>>"$LOG"; fi
  else
    "$FBINK" -q -m -y -3 -S 3 "Clock waiting for the next update  $(date +%H:%M)" 2>>"$LOG"
  fi
}

note() { "$FBINK" -q -m -y -1 -S 2 "$1" 2>>"$LOG"; }

n=0; last_fetch=0
fetch || note "Offline: showing the last saved dashboard"
draw_dash; draw_clock 0
while :; do
  # wake just after the minute turns
  s=$(date +%S); sleep $(( 61 - ${s#0} ))
  n=$((n + 1)); m=$(date +%M); m=${m#0}
  if [ $((m % 15)) -eq 2 ] || [ "$n" -ge 20 -a $((n % 15)) -eq 0 -a ! -s "$DIR/live/clock/$(date +%H%M).png" ]; then
    if fetch; then draw_dash; draw_clock 0
    else note "Offline: showing the last saved dashboard  $(date +%H:%M)"; draw_clock 0; fi
  else
    # a flash every 10 minutes clears e-ink ghosting in the clock
    if [ $((m % 10)) -eq 0 ]; then draw_clock 1; else draw_clock 0; fi
  fi
done
