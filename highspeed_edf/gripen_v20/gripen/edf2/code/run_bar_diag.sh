#!/bin/bash
set -u
D=/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2
mkdir -p "$D/fea/diag"
cp "$D/code/fea_bar_diag.py" "$D/fea/diag/"
cd "$D/fea/diag"
python3 fea_bar_diag.py 2>&1 | tail -n 24