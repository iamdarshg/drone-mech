#!/bin/bash
set -u
D=/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2/fea/blade5
echo "=== ccx.log errors ==="
grep -i -E 'error|warning|singular|not positive' "$D/full/ccx.log" 2>/dev/null | head -14
echo
echo "=== tail of ccx.log ==="
tail -n 12 "$D/full/ccx.log" 2>/dev/null
echo
echo "=== .sta ==="
cat "$D/full/m.sta" 2>/dev/null | tail -6