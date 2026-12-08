#!/bin/bash
set -u
D=/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2
mkdir -p "$D/fea/blade5"
cp "$D/code/fea_blade_5loads.py" "$D/fea/blade5/"
cd "$D/fea/blade5"
python3 fea_blade_5loads.py 2>&1 | tail -n 22