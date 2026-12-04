#!/bin/bash
# Prove the three arms actually differ. A barrier/limiter A/B whose arms turn out
# byte-identical proves nothing: the earlier BC A/B gave three identical runs for
# exactly that reason (the thing I varied was not an input).
O=/root/aero/ortho
for a in base corr10 lim; do
  echo "== $a"
  echo -n "  nNonOrthogonalCorrectors: "
  awk '/^SIMPLE$/{f=1} f&&/nNonOrthogonalCorrectors/{print $2; exit}' "$O/$a/system/fvSolution"
  echo -n "  div(phi,U): "
  awk '/^divSchemes$/{f=1} f&&/div\(phi,U\)/{print $2,$3,$4,$5; exit}' "$O/$a/system/fvSchemes"
  echo -n "  laplacianSchemes: "
  awk '/^laplacianSchemes$/{f=1} f&&/^ *default/{print $2,$3,$4,$5; exit}' "$O/$a/system/fvSchemes"
  echo -n "  relaxed U: "
  awk '/^relaxationFactors$/{f=1} f&&/^ *U /{print $2; exit}' "$O/$a/system/fvSolution"
  echo -n "  0/U internalField: "
  awk '/^internalField/{print $2,$3,$4,$5; exit}' "$O/$a/0/U"
  echo -n "  0/phi present: "
  [ -e "$O/$a/0/phi" ] && echo yes || echo no
  echo -n "  log steps: "
  grep -c '^Time = ' "$O/$a/log.simpleFoam"
done

echo
echo "=== pairwise fvSolution identity (must NOT be identical) ==="
if diff -q "$O/base/system/fvSolution" "$O/corr10/system/fvSolution" >/dev/null; then
  echo "  base == corr10 : IDENTICAL  <-- the arm did not take"
else
  echo "  base != corr10 : differs (ok)"
  diff "$O/base/system/fvSolution" "$O/corr10/system/fvSolution" | head -8
fi
if diff -q "$O/corr10/system/fvSchemes" "$O/lim/system/fvSchemes" >/dev/null; then
  echo "  corr10 == lim (schemes): IDENTICAL  <-- the arm did not take"
else
  echo "  corr10 != lim (schemes): differs (ok)"
  diff "$O/corr10/system/fvSchemes" "$O/lim/system/fvSchemes" | head -8
fi
