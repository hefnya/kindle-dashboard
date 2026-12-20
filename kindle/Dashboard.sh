#!/bin/sh
# Name: Dashboard
# Author: Evening Reader
# Starts the reflection dashboard. Press the power button to return to the Kindle.
mkdir -p /mnt/us/dashboard
cp /mnt/us/dashboard/loop.sh /tmp/dash-loop.sh 2>/dev/null
chmod +x /tmp/dash-loop.sh
nohup /bin/sh /tmp/dash-loop.sh >/dev/null 2>&1 &
