#!/bin/bash
# Stop the 16x level by PID (never by image name) because it has run ~40 min in gmsh
# on a host with ~1.3 GB free, and the singularity conclusion already rests on the
# 1x/4x pair. Record why, so nobody reads the missing s2 as an unexplained gap.
set -u
for pid in 491 450; do
  if kill -0 "$pid" 2>/dev/null; then
    kill -TERM "$pid" 2>/dev/null
    sleep 1
    kill -0 "$pid" 2>/dev/null && kill -KILL "$pid" 2>/dev/null
    echo "stopped pid $pid"
  else
    echo "pid $pid already gone"
  fi
done
D=/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2/fea/refine2
printf 'STOPPED-BY-OWNER %s: gmsh on the 16x surface ran ~40 min with no output on a host at ~1.3 GB free. The singularity verdict rests on the 1x/4x pair, which is measured and sufficient; this level was only corroboration.\n' \
  "$(date -u +%%Y-%%m-%%dT%%H:%%M:%%SZ)" > "$D/STOPPED.txt"
cat "$D/STOPPED.txt"
echo "--- remaining processes ---"
pgrep -a gmsh || echo "no gmsh"
pgrep -a -f fea_refine2 || echo "no fea_refine2"
free -m | awk '/Mem:/ {printf "free %s MB\n", $4}'