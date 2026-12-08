#!/bin/bash
# Detached REAL refinement: subdivide the STL 1x/4x/16x/64x so the mesh genuinely
# changes, then solve the full five-load case on each.
set -u
D=/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2
RUN="$D/fea/refine2"
mkdir -p "$RUN"
cp "$D/code/fea_refine2.py" "$RUN/"
: > "$RUN/run.log"
rm -f "$RUN/.done" "$RUN/FAILED"
cd "$RUN" || exit 1
nohup setsid python3 fea_refine2.py > "$RUN/run.log" 2>&1 < /dev/null &
echo "detached refine2 pid=$!"
sleep 2
exit 0