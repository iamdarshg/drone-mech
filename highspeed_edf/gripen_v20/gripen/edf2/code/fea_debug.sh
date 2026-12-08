#!/bin/bash
# Reproduce one CENTRIF case and show ccx's actual complaint.
set -u
D=/tmp/fp
rm -rf $D; mkdir -p $D
cd $D
cp /mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2/code/fea_probe.py .
mkdir -p A
python3 - <<'PY'
import sys
sys.path.insert(0,'/tmp/fp')
import fea_probe as F
F.build_inp('/tmp/fp/A/m.inp','EALL, CENTRIF, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0e+06')
print("wrote", "/tmp/fp/A/m.inp")
PY
echo "=== DLOAD / SOLID SECTION lines ==="
grep -n -E 'DLOAD|CENTRIF|SOLID|MATERIAL|DENSITY|BOUNDARY' A/m.inp
echo "=== run ccx ==="
cd $D/A
ccx -i m > ccx.log 2>&1
echo "exit=$?"
echo "--- errors ---"
grep -i -E 'error|warning' ccx.log | head -12
echo "--- files ---"
ls
echo "--- dat stress tail ---"
[ -f m.dat ] && grep -n -A4 -i 'stress' m.dat | head -20 || echo "no .dat"