#!/bin/bash
set -u
D=/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2
mkdir -p "$D/fea/corrected"
cp "$D/code/fea_verify_centrif.py" "$D/fea/corrected/"
cd "$D/fea/corrected"
python3 fea_verify_centrif.py 2>&1 | tail -n 22