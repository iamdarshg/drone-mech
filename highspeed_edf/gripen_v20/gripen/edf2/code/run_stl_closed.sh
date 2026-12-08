#!/bin/bash
set -u
D=/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2
cp "$D/code/fea_stl_closed.py" "$D/fea/"
cd "$D/fea"
python3 fea_stl_closed.py 2>&1 | tail -n 16
echo "rc=$?"