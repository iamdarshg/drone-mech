#!/bin/bash
set -u
D=/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2
mkdir -p "$D/fea/order"
cp "$D/code/fea_order_probe.py" "$D/fea/order/"
cd "$D/fea/order"
python3 fea_order_probe.py 2>&1 | tail -12