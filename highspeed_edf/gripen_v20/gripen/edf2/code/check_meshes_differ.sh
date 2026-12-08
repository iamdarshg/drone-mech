#!/bin/bash
# Are the three "different" meshes actually different? Identical tet counts for
# clmax 1.0/0.7/0.5 would make the refinement study vacuous and its verdict false.
set -u
D=/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2/fea/singularity
for c in cl1.00 cl0.70 cl0.50; do
  f="$D/$c/b.msh"
  if [ -f "$f" ]; then
    n=$(awk '/^\$Nodes/{f=1;next} /^\$EndNodes/{f=0} f&&NF>0' "$f" | head -1)
    t=$(awk '/^\$Elements/{f=1;next} /^\$EndElements/{f=0} f&&NF>0&&$2==4{c++} END{print c+0}' "$f")
    printf '%-8s size=%-8s declared_nodes=%-6s tets=%-6s sha=%s\n' \
      "$c" "$(stat -c%s "$f")" "$n" "$t" "$(sha256sum "$f" | cut -c1-16)"
  else
    echo "$c  MISSING b.msh"
  fi
done
echo
echo "=== the .geo actually used ==="
grep -H CharacteristicLengthMax "$D"/cl*/b.geo 2>/dev/null