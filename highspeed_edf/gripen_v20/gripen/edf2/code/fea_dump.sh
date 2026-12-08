#!/bin/bash
# Dump the raw *EL PRINT stress rows for each variant so the parse is auditable.
set -u
B=/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2/fea/probe
for v in A_point_dir_w2 B_w2_point_dir C_point_dir_w; do
  echo "================ $v ================"
  D="$B/$v"
  [ -d "$D" ] || { echo "missing"; continue; }
  echo "--- DLOAD line ---"
  grep -i CENTRIF "$D/m.inp"
  echo "--- .dat stresses section ---"
  awk '/stresses/{f=1} f' "$D/m.dat" | head -24
  echo
done