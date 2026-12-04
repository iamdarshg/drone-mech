#!/bin/bash
# The REAL cause, found by reading createFields.H instead of theorising.
#
# potentialFoam's own createFields.H does NOT use createPhi.H. It says:
#
#     volVectorField U (..., IOobject::MUST_READ, IOobject::AUTO_WRITE, ...);
#     U = dimensionedVector(U.dimensions(), Zero);      // <-- internal field ZEROED
#     surfaceScalarField phi (..., IOobject::NO_READ, ...);   // <-- phi NEVER read
#     if (args.found("initialiseUBCs")) { U.correctBoundaryConditions(); phi = fvc::flux(U); }
#
# Consequences:
#   * every 0/U internalField is DISCARDED before the solve, so forcing U uniform
#     cannot change anything (both "clean" arms agreed exactly - now explained);
#   * 0/phi is NO_READ, so the inherited flux file was never read either (my
#     "poisoned 0/phi" theory is DEAD);
#   * without -initialiseUBCs, phi = fvc::flux(U) is built from a U whose internal
#     field is zero, so phi is non-zero only on boundary faces. Solving
#     laplacian(Phi) = div(phi) then gives a Phi that carries that boundary-only
#     flux, and U = fvc::reconstruct(phi) reconstructs a field that is
#     near-zero through the whole interior - which is exactly the measured
#     "74% below 1 m/s, median 0.77 m/s" signature.
#
# OpenFOAM's own tutorials invoke this as `potentialFoam -initialiseUBCs`.
# So the missing flag is the defect, and it is mine, in the same way the missing
# Phi solver entry was.
set -o pipefail
source /usr/lib/openfoam/openfoam2406/etc/bashrc 2>/dev/null

BASE=/root/aero/gripen_welded
OUT=/root/aero/ubcs
NEED_MB="${NEED_MB:-600}"

avail=$(awk '/MemAvailable/ {printf "%d", $2/1024}' /proc/meminfo)
echo "available: ${avail} MB (floor ${NEED_MB})"
[ "$avail" -lt "$NEED_MB" ] && { echo "REFUSING: low RAM"; exit 3; }

rm -rf "$OUT"; mkdir -p "$OUT"

for tag in plain initialise; do
  C="$OUT/$tag"
  mkdir -p "$C"
  cp -r "$BASE/0" "$C/0"; cp -r "$BASE/constant" "$C/constant"; cp -r "$BASE/system" "$C/system"
  find "$C" -maxdepth 1 -type d -regex '.*/[0-9][0-9.]*$' ! -name 0 -exec rm -rf {} +

  # put U's internal field back to something sane in BOTH arms so the arms differ
  # only by the flag (U is zeroed by the solver anyway, but this keeps it honest)
  python3 - "$C/0/U" <<'PY'
import re, sys
p = sys.argv[1]
t = open(p).read()
new, n = re.subn(r'internalField\s+nonuniform\s+List<vector>\s*\n\s*\d+\s*\n\(.*?\n\)\s*;',
                 'internalField   uniform (83.9 0 0);', t, count=1, flags=re.S)
if n != 1:
    new, n = re.subn(r'internalField\s+[^;]*;', 'internalField   uniform (83.9 0 0);', t, count=1)
open(p, 'w').write(new)
print(f"  internalField -> uniform (83.9 0 0)  (substitutions {n})")
PY
  # drop any inherited flux, which is NO_READ anyway, so the case is unambiguous
  rm -f "$C/0/phi" "$C/0/Phi"

  cd "$C" || exit 1
  if [ "$tag" = "initialise" ]; then
    timeout 1200 potentialFoam -noFunctionObjects -initialiseUBCs > log.potentialFoam 2>&1
  else
    timeout 1200 potentialFoam -noFunctionObjects                    > log.potentialFoam 2>&1
  fi
  rc=$?
  echo "[$tag] rc=$rc"
  grep -E 'Continuity error|Interpolated velocity|ExecutionTime' log.potentialFoam | head -3
  [ -f 0/U ] && cp 0/U "/mnt/c/kictmp/u_dump/ubcs_${tag}_U" && echo "  saved ubcs_${tag}_U"
  cd /root/aero || exit 1
done
echo "--- done ---"
