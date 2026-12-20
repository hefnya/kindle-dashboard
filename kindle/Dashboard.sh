#!/bin/sh
# Name: Dashboard
# Author: Evening Reader
# Starts the reflection dashboard. Tap the screen to return to the Kindle.
D=/mnt/us/dashboard; B=$D/boot.txt
mkdir -p $D
{
  echo "== launch $(date -u)"
  echo "running before:"; ps | grep -E 'dash-loop|loop\.sh' | grep -v grep
  echo "date math: $(date -u -d @0 +%Y 2>&1)  epoch: $(date -u +%s)"
  for c in lipc-set-prop curl dd stop start; do echo "$c: $(command -v $c)"; done
  for e in /dev/input/event*; do echo "$e $(cat /sys/class/input/${e##*/}/device/name 2>&1)"; done
} >> $B 2>&1
# stop every earlier copy, so a stale one can never hold the screen
for p in $(ps | grep -E 'dash-loop' | grep -v grep | awk '{print $1}'); do kill $p 2>/dev/null; done
sleep 2
rm -f /tmp/dashboard.pid
T=/tmp/dash-loop-$(date +%s).sh
cp $D/loop.sh $T && chmod +x $T
nohup /bin/sh $T >> $B 2>&1 &
echo "started $T pid $!" >> $B
