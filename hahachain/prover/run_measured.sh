#!/bin/bash
# usage: run_measured.sh <log> <cmd...>  — runs cmd, samples peak RSS (MB) of the process tree + /dev/shm use every 2s
log=$1; shift
"$@" > "$log" 2>&1 &
pid=$!
peak=0; shmpeak=0
while kill -0 $pid 2>/dev/null; do
  rss=$(ps -o rss= --ppid $pid -p $pid 2>/dev/null | awk '{s+=$1} END {print int(s/1024)}')
  shm=$(du -sm /dev/shm 2>/dev/null | cut -f1)
  [ "$rss" -gt "$peak" ] 2>/dev/null && peak=$rss
  [ "$shm" -gt "$shmpeak" ] 2>/dev/null && shmpeak=$shm
  sleep 2
done
wait $pid; rc=$?
echo "MEASURED exit=$rc peak_rss_mb=$peak peak_shm_mb=$shmpeak" >> "$log"
