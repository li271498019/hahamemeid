#!/bin/bash
# usage: run_measured2.sh <log> <cmd...> — like run_measured.sh, plus peak swap used (MB) and wall seconds
log=$1; shift
t0=$(date +%s)
"$@" > "$log" 2>&1 &
pid=$!
peak=0; shmpeak=0; swpeak=0; sw0=$(free -m | awk '/Swap/{print $3}')
while kill -0 $pid 2>/dev/null; do
  rss=$(ps -o rss= --ppid $pid -p $pid 2>/dev/null | awk '{s+=$1} END {print int(s/1024)}')
  shm=$(du -sm /dev/shm 2>/dev/null | cut -f1)
  sw=$(free -m | awk '/Swap/{print $3}')
  [ "$rss" -gt "$peak" ] 2>/dev/null && peak=$rss
  [ "$shm" -gt "$shmpeak" ] 2>/dev/null && shmpeak=$shm
  [ "$sw" -gt "$swpeak" ] 2>/dev/null && swpeak=$sw
  sleep 2
done
wait $pid; rc=$?
echo "MEASURED exit=$rc wall_s=$(( $(date +%s) - t0 )) peak_rss_mb=$peak peak_shm_mb=$shmpeak peak_swap_used_mb=$swpeak swap_at_start_mb=$sw0" >> "$log"
