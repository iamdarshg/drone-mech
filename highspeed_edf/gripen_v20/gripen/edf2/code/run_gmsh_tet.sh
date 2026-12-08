#!/bin/bash
# gmsh handles an STL directly as input; going through a hand-written .geo merged it
# as a discrete SHELL and produced 3128 triangles / 0 tets while exiting 0.
set -u
D=/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2
cd "$D/fea/blade"

echo "=== attempt 1: pass the STL straight to gmsh -3 ==="
gmsh -3 "$D/geometry/stage1_blade.stl" -format msh2 -o blade_tet.msh \
     -clmax 0.7 -clmin 0.3 2>&1 | grep -i -E 'error|warning|nodes|elements|volume' | head -10
if [ -f blade_tet.msh ]; then
  awk '/^\$Elements/{f=1;next} /^\$EndElements/{f=0} f && NF>0 {c[$2]++} END{for(t in c) printf "  type %s : %d\n", t, c[t]}' blade_tet.msh | sort -k2
fi

echo
echo "=== attempt 2: explicit Surface Loop + Volume in a .geo ==="
cat > blade2.geo <<'GEO'
Merge "STLFILE";
Mesh.CharacteristicLengthMax = 0.7;
Mesh.CharacteristicLengthMin = 0.3;
Mesh.ElementOrder = 1;
GEO
sed -i "s|STLFILE|$D/geometry/stage1_blade.stl|" blade2.geo
cat >> blade2.geo <<'GEO'
vol[] = Volume "*";
Printf("volumes found: %g", #vol[]);
Mesh 3;
GEO
gmsh -3 blade2.geo -format msh2 -o blade_tet2.msh 2>&1 | grep -i -E 'error|warning|volumes found|nodes|elements' | head -10
if [ -f blade_tet2.msh ]; then
  echo "--- types in blade_tet2 ---"
  awk '/^\$Elements/{f=1;next} /^\$EndElements/{f=0} f && NF>0 {c[$2]++} END{for(t in c) printf "  type %s : %d\n", t, c[t]}' blade_tet2.msh | sort -k2
fi