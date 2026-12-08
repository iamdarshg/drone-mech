#!/bin/bash
set -u
D=/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2
cp "$D/code/fea_read_refine.py" "$D/fea/refine2/"
cd "$D/fea/refine2"
python3 fea_read_refine.py 2>&1 | tail -n 20