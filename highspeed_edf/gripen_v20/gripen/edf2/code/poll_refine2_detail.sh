#!/bin/bash
set -u
B=/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2/fea/refine2
for s in s0 s1 s2 s3; do
  d="$B/$s"
  [ -d "$d" ] || continue
  echo "--- $s ---"
  ls -la "$d" 2>/dev/null | awk 'NR>3 {printf "   %-14s %10s\n", $9, $5}'
  # solver progress lives in the .cvg (convergence) and .sta
  if [ -f "$d/m.cvg" ]; then
    echo "   cvg lines: $(wc -l < "$d/m.cvg")  last: $(tail -1 "$d/m.cvg" | cut -c1-60)"
  fi
  if [ -f "$d/m.sta" ]; then
    echo "   sta: $(tail -1 "$d/m.sta")"
  fi
done
echo "=== ccx processes ==="
pgrep -a ccx || echo "no ccx running"
echo "=== host free ==="
free -m | awk '/Mem:/ {printf "   free %s MB, available %s MB\n", $4, $7}'