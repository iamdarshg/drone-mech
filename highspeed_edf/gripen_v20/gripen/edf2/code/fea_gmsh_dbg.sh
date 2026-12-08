#!/bin/bash
set -u
D=/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2
echo "=== gmsh version ==="
gmsh --version 2>&1 | head -2
echo
echo "=== the .geo it tried ==="
cat "$D/fea/blade/blade.geo" 2>/dev/null
echo
echo "=== does the STL exist and parse as STL? ==="
ls -la "$D/geometry/stage1_blade.stl"
echo
echo "=== run gmsh with FULL output ==="
cd "$D/fea/blade"
gmsh -3 blade.geo -format msh2 -o blade.msh 2>&1 | head -30
echo "rc=$?"
echo
echo "=== msh? ==="
ls -la blade.msh 2>&1 | head -2