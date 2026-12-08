#!/bin/bash
set -u
D=/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2
mkdir -p "$D/fea/blade"
cp "$D/code/fea_blade_combined.py" "$D/fea/blade/"
cd "$D/fea/blade"
python3 fea_blade_combined.py 2>&1 | tail -26