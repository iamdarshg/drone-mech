#!/bin/bash
# Show what ccx actually produced for one CENTRIF variant.
set -u
D=/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2/fea/probe/A_point_dir_w2
echo "=== files in $D ==="
ls -la "$D"
echo
echo "=== .sta ==="
cat "$D/m.sta" 2>/dev/null || echo "(no .sta)"
echo
echo "=== .dat (first 40 lines) ==="
sed -n '1,40p' "$D/m.dat" 2>/dev/null || echo "(no .dat)"
echo
echo "=== .dat line count ==="
wc -l "$D/m.dat" 2>/dev/null || true
echo
echo "=== grep stresses ==="
grep -n -i -E 'stress|disp' "$D/m.dat" 2>/dev/null | head -10 || echo "(none)"