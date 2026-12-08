#!/bin/bash
set -u
D=/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2
mkdir -p "$D/fea/rf"
cp "$D/code/fea_rf_probe.py" "$D/fea/rf/"
cd "$D/fea/rf"
python3 fea_rf_probe.py 2>&1 | tail -n 16