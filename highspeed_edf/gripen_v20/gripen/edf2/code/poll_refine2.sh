#!/bin/bash
set -u
D=/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2/fea/refine2
echo "=== files ==="
ls -la "$D" 2>&1 | head -10
echo "=== run.log ($(wc -l < "$D/run.log" 2>/dev/null || echo 0) lines) ==="
cat "$D/run.log" 2>&1
echo "=== running? ==="
pgrep -a -f fea_refine2 || echo "not running"
echo "=== subdirs ==="
for s in s0 s1 s2 s3; do
  [ -d "$D/$s" ] && printf '%s tets=%s\n' "$s" "$(awk '/^\$Elements/{f=1;next} /^\$EndElements/{f=0} f&&NF>0&&$2==4{c++} END{print c+0}' "$D/$s/b.msh" 2>/dev/null)"
done