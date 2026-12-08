#!/bin/bash
set -u
D=/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2
# fix the stray %% in the stop note (printf escaped it literally)
S="$D/fea/refine2/STOPPED.txt"
if [ -f "$S" ]; then
  sed -i "s|^STOPPED-BY-OWNER %Y-%m-%dT%H:%M:%SZ:|STOPPED-BY-OWNER $(date -u +%Y-%m-%dT%H:%M:%SZ):|" "$S"
fi
cp "$D/code/fea_peak_location.py" "$D/fea/refine2/"
cd "$D/fea/refine2"
python3 fea_peak_location.py 2>&1 | tail -n 16