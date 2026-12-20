#!/bin/sh
# Kindle reflection dashboard. Shows the picture GitHub draws every 15 min,
# the clock every minute and today's page goal. Tap the screen to leave.
BASE="https://hefnya.github.io/kindle-dashboard"
DIR=/mnt/us/dashboard
TMP=/tmp/dash
LOG="$DIR/log.txt"
PIDFILE=/tmp/dashboard.pid
FBINK=/mnt/us/libkh/bin/fbink; [ -x "$FBINK" ] || FBINK=/mnt/us/koreader/fbink

log() { echo "$(date -u '+%Y-%m-%d %H:%M:%S')Z $*" >> "$LOG"; }
mkdir -p "$DIR" "$TMP"
[ -f "$LOG" ] && [ "$(wc -c < "$LOG")" -gt 200000 ] && tail -n 300 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"
echo $$ > "$PIDFILE"
log "start v3 pid $$ (fbink: $FBINK)"

WATCHERS=""
restore() {
  log "stop: giving the screen back to the Kindle"
  "$FBINK" -q -c -f -m -y -2 -S 4 "Returning to your Kindle..." 2>>"$LOG"
  for p in $WATCHERS; do kill "$p" 2>/dev/null; done
  lipc-set-prop com.lab126.powerd preventScreenSaver 0 2>/dev/null
  start lab126_gui 2>/dev/null || start framework 2>/dev/null
  ( sleep 25; lipc-set-prop com.lab126.appmgrd start app://com.lab126.booklet.home 2>/dev/null ) &
  rm -f "$PIDFILE"; exit 0
}
trap restore INT TERM

val() { grep "^$1=" "$DIR/live/manifest.txt" 2>/dev/null | cut -d= -f2; }

# Local time = the Kindle's UTC clock + the offset GitHub sends (the Kindle's
# own zone rules predate BC's permanent daylight time).
now_local() {
  off=$(val utc_offset_min); [ -n "$off" ] || off=-420
  loc=$(( $(date -u +%s) + off * 60 ))
  HHMM=$(date -u -d "@$loc" +%H%M 2>/dev/null)
  DAY=$(date -u -d "@$loc" +%Y-%m-%d 2>/dev/null)
}

fetch() {
  rm -rf "$TMP/new" "$TMP/b.tgz"; mkdir -p "$TMP/new"
  if curl -sfL --max-time 30 -o "$TMP/b.tgz" "$BASE/bundle.tar.gz" 2>>"$LOG" \
     || curl -sfkL --max-time 30 -o "$TMP/b.tgz" "$BASE/bundle.tar.gz" 2>>"$LOG"; then
    if tar -xzf "$TMP/b.tgz" -C "$TMP/new" 2>>"$LOG" && [ -s "$TMP/new/dash.png" ]; then
      rm -rf "$DIR/live.old"; mv "$DIR/live" "$DIR/live.old" 2>/dev/null; cp -R "$TMP/new" "$DIR/live" 2>/dev/null; rm -rf "$TMP/new"; rm -rf "$DIR/live.old"
      log "fetched $(val generated) pack=$(val pack)"
      ensure_pack; return 0
    fi
  fi
  log "fetch failed"; return 1
}

ensure_pack() {   # the 1440 clock frames and the goal frames; fetched only when the design changes
  want=$(val pack); have=$(cat "$DIR/pack/version" 2>/dev/null)
  [ -n "$want" ] && [ "$want" != "$have" ] || return 0
  log "updating clock pack $have -> $want"
  rm -rf "$TMP/p" "$TMP/p.tgz"; mkdir -p "$TMP/p"
  if (curl -sfL --max-time 120 -o "$TMP/p.tgz" "$BASE/pack.tar.gz" || curl -sfkL --max-time 120 -o "$TMP/p.tgz" "$BASE/pack.tar.gz") 2>>"$LOG" \
     && tar -xzf "$TMP/p.tgz" -C "$TMP/p" 2>>"$LOG" && [ -s "$TMP/p/version" ]; then
    rm -rf "$DIR/pack"; mv "$TMP/p" "$DIR/pack"; rm -f "$TMP/p.tgz"; log "clock pack ready"
  else log "clock pack download failed"; fi
}

draw_dash() { LAST_GOAL=""; [ -s "$DIR/live/dash.png" ] && "$FBINK" -q -f -g file="$DIR/live/dash.png" 2>>"$LOG"; }

draw_clock() {    # $1 = 1 for a flash refresh
  now_local; f="$DIR/pack/clock/$HHMM.png"; x=$(val clock_x); y=$(val clock_y)
  if [ -s "$f" ] && [ -n "$x" ]; then
    if [ "$1" = 1 ]; then "$FBINK" -q -f -g file="$f",x="$x",y="$y" 2>>"$LOG"; else "$FBINK" -q -g file="$f",x="$x",y="$y" 2>>"$LOG"; fi
  else log "no clock frame for $HHMM"; fi
}

draw_goal() {
  now_local; n=0
  if [ -f "$DIR/pages_today.txt" ]; then
    set -- $(cat "$DIR/pages_today.txt"); [ "$1" = "$DAY" ] && n=${2:-0}
  fi
  [ "$n" -gt 20 ] 2>/dev/null && n=20
  [ "$n" = "$LAST_GOAL" ] && return 0
  f="$DIR/pack/goal/$(printf %02d "$n").png"; x=$(val goal_x); y=$(val goal_y)
  [ -s "$f" ] && [ -n "$x" ] && "$FBINK" -q -g file="$f",x="$x",y="$y" 2>>"$LOG" && LAST_GOAL=$n
}

note() { "$FBINK" -q -m -y -1 -S 2 "$1" 2>>"$LOG"; }

# prove drawing works before touching the Kindle interface
if fetch; then FIRST_FETCH=ok; else log "no network yet, using the saved picture"; fi
if ! "$FBINK" -q -g file="$DIR/live/dash.png" 2>>"$LOG"; then log "fbink cannot draw, leaving the Kindle alone"; rm -f "$PIDFILE"; exit 1; fi
log "draw test ok"

# take over the screen and stay awake
sleep 4
lipc-set-prop com.lab126.powerd preventScreenSaver 1 2>/dev/null
stop lab126_gui 2>/dev/null || stop framework 2>/dev/null
sleep 3
lipc-set-prop com.lab126.wifid enable 1 2>/dev/null
draw_dash || { log "draw failed after takeover"; restore; }
draw_clock 0; draw_goal
# WiFi is only on now: fetch fresh data if the first try failed
if [ "$FIRST_FETCH" != ok ]; then sleep 12 & wait $!; fetch && { draw_dash; draw_clock 0; draw_goal; }; fi
now_local; log "local time $DAY $HHMM"

# tap anywhere (or press a button) to leave: wait for one event from each input device
sleep 2
for ev in /dev/input/event*; do
  nm=$(cat /sys/class/input/$(basename $ev)/device/name 2>/dev/null)
  log "watching $ev ($nm)"
  ( exec 3<"$ev"
    # raw input events are 16 bytes: time(8) type(2) code(2) value(4). Only a finger
    # touching down (BTN_TOUCH 330) or the power key (116) pressed counts.
    while ev16=$(dd bs=16 count=1 <&3 2>/dev/null | od -An -tu2 -v); do
      set -- $ev16; [ $# -ge 7 ] || { log "cannot read $ev"; exit 0; }
      if [ "$5" = 1 ] && [ "$7" = 1 ] && { [ "$6" = 330 ] || [ "$6" = 116 ]; }; then
        log "press on $ev (code $6)"; kill -TERM $$; exit 0
      fi
    done ) &
  WATCHERS="$WATCHERS $!"
done

n=0
while :; do
  s=$(date -u +%S); sleep $(( 61 - ${s#0} )) & wait $!   # wait, unlike sleep, lets a tap interrupt at once
  [ -s "$DIR/live/dash.png" ] || { log "storage gone (USB?)"; restore; }
  n=$((n + 1)); now_local; m=${HHMM#??}; m=${m#0}
  if [ $((m % 15)) -eq 2 ]; then
    if fetch; then draw_dash; draw_clock 0; draw_goal; else draw_clock 0; draw_goal; fi
  else
    if [ $((m % 10)) -eq 0 ]; then draw_clock 1; else draw_clock 0; fi
    draw_goal
  fi
done
