#!/bin/bash
set -u
D=/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2/fea/singularity
echo "=== dir ==="
ls -la "$D" 2>&1 | head -12
echo "=== run.log ==="
cat "$D/run.log" 2>&1 | tail -n 20
echo "=== processes ==="
pgrep -a -f fea_singularity || echo "none running"