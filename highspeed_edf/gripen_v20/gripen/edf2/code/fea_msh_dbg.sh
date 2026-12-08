#!/bin/bash
set -u
D=/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2
cd "$D/fea/blade"
echo "=== msh size ==="
ls -la blade.msh
echo "=== element type histogram ==="
awk '/^\$Elements/{f=1;next} /^\$EndElements/{f=0} f && NF>0 && $1 !~ /^#/ {if(NF>=2) c[$2]++} END{for(t in c) printf "  type %s : %d\n", t, c[t]}' blade.msh | sort -k2
echo "=== header ==="
head -5 blade.msh
echo "=== is the STL watertight per gmsh? ==="
gmsh -3 blade.geo 2>&1 | grep -i -E 'error|warning|volume|surface|nodes|elements' | head -14