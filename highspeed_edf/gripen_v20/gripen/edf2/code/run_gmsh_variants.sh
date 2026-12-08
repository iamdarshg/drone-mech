#!/bin/bash
# Find a gmsh incantation that actually tetrahedralises this CLOSED STL.
# The STL is watertight (0 open edges, volume 669.066 mm3) so the failure is purely
# a matter of telling gmsh which volume to fill.
set -u
D=/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2
STL="$D/geometry/stage1_blade.stl"
cd "$D/fea/blade"

count_tets() {
  local f="$1"
  [ -f "$f" ] || { echo "   (no file)"; return; }
  awk '/^\$Elements/{f=1;next} /^\$EndElements/{f=0} f && NF>0 {c[$2]++} END{
        if (c[4]) printf "   TETS: %d\n", c[4]; else printf "   NO TETS (type2=%d)\n", c[2]}' "$f"
}

echo "=== V1: Surface{:} -> Surface Loop -> Volume (gmsh script) ==="
cat > v1.geo <<GEO
Merge "$STL";
Mesh.CharacteristicLengthMax = 0.8;
Mesh.ElementOrder = 1;
Surface Loop(1) = Surface{:};
Volume(1) = {1};
Mesh 3;
GEO
gmsh -3 v1.geo -format msh2 -o v1.msh 2>&1 | grep -iE 'error|warning|nodes [0-9]|elements [0-9]' | head -6
count_tets v1.msh

echo "=== V2: Surface Loop from the merged surface list ==="
cat > v2.geo <<GEO
Merge "$STL";
Mesh.CharacteristicLengthMax = 0.8;
Mesh.ElementOrder = 1;
s() = Surface "*";
Physical Volume(1) = {Volume{:}};
GEO
gmsh -3 v2.geo -format msh2 -o v2.msh 2>&1 | grep -iE 'error|warning|nodes [0-9]|elements [0-9]' | head -6
count_tets v2.msh

echo "=== V3: convert STL to a BREP via gmsh's built-in repair, then mesh ==="
gmsh "$STL" -3 -format msh2 -o v3.msh -clmax 0.8 -optimize 2>&1 | grep -iE 'error|warning|nodes [0-9]|elements [0-9]' | head -6
count_tets v3.msh

echo "=== V4: STL -> .step via gmsh, then mesh the volume ==="
gmsh "$STL" -0 -o v4.step 2>&1 | grep -iE 'error|error' | head -3
cat > v4.geo <<GEO
Merge "v4.step";
Mesh.CharacteristicLengthMax = 0.8;
Mesh 3;
GEO
gmsh -3 v4.geo -format msh2 -o v4.msh 2>&1 | grep -iE 'error|warning' | head -4
count_tets v4.msh