#!/bin/bash
set -u
echo "=== gmsh / python processes ==="
pgrep -a gmsh || echo "no gmsh"
pgrep -a -f fea_refine2 || echo "no fea_refine2"
echo
echo "=== s2 dir ==="
ls -la /mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2/fea/refine2/s2 2>/dev/null
echo
echo "=== host memory ==="
free -m | awk '/Mem:/ {printf "free %s MB / total %s MB\n", $4, $2}'