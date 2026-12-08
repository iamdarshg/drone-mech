#!/bin/bash
set -u
D=/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2
mkdir -p "$D/fea/cert"
cp "$D/code/fea_certify.py" "$D/fea/cert/"
cd "$D/fea/cert"
python3 fea_certify.py 2>&1 | tail -n 14