#!/bin/bash
set -u
D=/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2
mkdir -p "$D/fea/refine"
cp "$D/code/fea_refine.py" "$D/fea/refine/"
cd "$D/fea/refine"
python3 fea_refine.py 2>&1 | tail -n 16