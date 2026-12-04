#!/bin/bash
# Does the divergence track non-orthogonality?
#
# The empty box proved the BC set and solver config are fine and the aircraft mesh
# is what breaks the run. The empty box had non-orthogonality max 0, average 0.
# The aircraft mesh has average 40.547 deg and 26,574 faces at interpolation
# weight < 0.05. So the leading candidate inside the mesh is non-orthogonality.
#
# This is the cheap test that can rank it: same mesh, same everything, only the
# number of non-orthogonal corrections changes. Three arms:
#
#   base   nNonOrthogonalCorrectors 3   (what has been diverging)
#   corr10 nNonOrthogonalCorrectors 10  (more outer corrections)
#   lim    nNonOrthogonalCorrectors 10  + limited-corrected laplacian  0.5
#
# A short endTime is deliberate: attempt 1 died at t=22, so 60 steps is more than
# enough to see whether an arm survives past the point of death. Reaching the end
# is NOT convergence - solver-gate.py decides that from the force history.
#
# The point of the test is falsification: if raising the corrections does not
# change the death, non-orthogonality is not the mechanism and the mesh needs a
# rebuild. If it does, the fix is a scheme change and no rebuild is needed.
set -o pipefail
source /usr/lib/openfoam/openfoam2406/etc/bashrc 2>/dev/null

BASE=/root/aero/gripen_welded
OUT=/root/aero/ortho
NEED_MB="${NEED_MB:-700}"
ENDT="${ENDT:-60}"

avail=$(awk '/MemAvailable/ {printf "%d", $2/1024}' /proc/meminfo)
echo "available: ${avail} MB (floor ${NEED_MB})"
[ "$avail" -lt "$NEED_MB" ] && { echo "REFUSING: low RAM"; exit 3; }

rm -rf "$OUT"; mkdir -p "$OUT"

run_arm () {
  local name="$1" ncorr="$2" limiter="$3"
  local C="$OUT/$name"
  mkdir -p "$C"
  cp -r "$BASE/0" "$C/0"; cp -r "$BASE/constant" "$C/constant"; cp -r "$BASE/system" "$C/system"
  find "$C" -maxdepth 1 -type d -regex '.*/[0-9][0-9.]*$' ! -name 0 -exec rm -rf {} +

  # FAIL CLOSED on the patch type. The welded case was left with `aircraft` as
  # `type patch` by a regex that silently matched 0 blocks; simpleFoam then aborts
  # at step 0 in nutWallFunction::checkType() with "Current patch type is patch",
  # which looks like a divergence but is a setup error. Never run an arm without
  # checking this.
  local atype
  atype=$(awk '/^    aircraft$/{f=1} f&&/^        type /{print $2; exit}' "$C/constant/polyMesh/boundary" | tr -d ';')
  if [ "$atype" != "wall" ]; then
    echo "[$name] REFUSING: aircraft patch type is '$atype', not 'wall'"
    return 1
  fi
  echo "[$name] aircraft patch type = $atype (ok)"

  # settle U back to a uniform freestream for every arm: identical start, so the
  # only variable is the correction count. potentialFoam's field is not usable
  # (see REPORT_WELDED_MESH.md) and the uniform start is what run 1 used.
  python3 - "$C/0/U" <<'PY'
import re, sys
p = sys.argv[1]
t = open(p).read()
new, n = re.subn(r'internalField\s+nonuniform\s+List<vector>\s*\n\s*\d+\s*\n\(.*?\n\)\s*;',
                 'internalField   uniform (83.9 0 0);', t, count=1, flags=re.S)
if n != 1:
    new, n = re.subn(r'internalField\s+[^;]*;', 'internalField   uniform (83.9 0 0);', t, count=1)
open(p, 'w').write(new)
print(f"  [{sys.argv[0]}] internalField rewritten ({n})")
PY
  rm -f "$C/0/phi" "$C/0/Phi"
  # re-lower k/omega for stability (they were raised back to donor defaults)
  python3 - "$C/0/k" 1e-3 <<'PY'
import re, sys
p, v = sys.argv[1], sys.argv[2]
t = open(p).read()
open(p,'w').write(re.sub(r'internalField\s+[^;]*;', f'internalField   uniform {v};', t, count=1))
PY
  python3 - "$C/0/omega" 10 <<'PY'
import re, sys
p, v = sys.argv[1], sys.argv[2]
t = open(p).read()
open(p,'w').write(re.sub(r'internalField\s+[^;]*;', f'internalField   uniform {v};', t, count=1))
PY

  # set the correction count for this arm
  python3 - "$C/system/fvSolution" "$ncorr" "$limiter" <<'PY'
import re, sys
p, ncorr, lim = sys.argv[1], sys.argv[2], sys.argv[3]
t = open(p).read()
t2, k = re.subn(r'(SIMPLE\s*\{[^}]*?nNonOrthogonalCorrectors\s+)\d+', r'\g<1>'+ncorr, t)
if k != 1:
    print(f"  FAIL: cannot set SIMPLE nNonOrthogonalCorrectors (subs {k})"); sys.exit(1)
open(p,'w').write(t2)
print(f"  SIMPLE nNonOrthogonalCorrectors -> {ncorr}")
PY
  [ $? -ne 0 ] && { echo "[$name] FAILED fvSolution"; return 1; }

  if [ -n "$limiter" ]; then
    python3 - "$C/system/fvSchemes" "$limiter" <<'PY'
import re, sys
p, lim = sys.argv[1], sys.argv[2]
t = open(p).read()
t2, k = re.subn(r'(laplacianSchemes\s*\{[^}]*?default\s+)Gauss linear corrected',
                r'\g<1>Gauss linear limited '+lim, t)
if k != 1:
    print(f"  FAIL: cannot rewrite laplacianSchemes (subs {k})"); sys.exit(1)
open(p,'w').write(t2)
print(f"  laplacianSchemes -> Gauss linear limited {lim}")
PY
    [ $? -ne 0 ] && { echo "[$name] FAILED fvSchemes"; return 1; }
  fi

  # short run, forces written every step so the gate can read the history
  python3 - "$C/system/controlDict" "$ENDT" <<'PY'
import re, sys
p, endt = sys.argv[1], sys.argv[2]
t = open(p).read()
t2, k = re.subn(r'(?m)^(\s*endTime\s+)\S+;', r'\g<1>'+endt+';', t)
if k != 1:
    print(f"  FAIL: cannot set endTime (subs {k})"); sys.exit(1)
t2, k2 = re.subn(r'(?m)^(\s*writeInterval\s+)\S+;', r'\g<1>'+endt+';', t2, count=1)
open(p,'w').write(t2)
print(f"  endTime -> {endt}  (writeInterval rewritten {k2})")
PY
  [ $? -ne 0 ] && { echo "[$name] FAILED controlDict"; return 1; }

  cd "$C" || return 1
  timeout 2400 simpleFoam -noFunctionObjects > log.simpleFoam 2>&1
  echo "[$name] rc=$?"
  # keep the force history: it is the only thing that says whether this worked
  [ -f postProcessing/forces/0/forces.dat ] && cp postProcessing/forces/0/forces.dat "/mnt/c/kictmp/u_dump/ortho_${name}_forces.dat"
  grep -cE '^Time = ' log.simpleFoam | sed 's/^/  steps completed: /'
  grep -c 'bounding k' log.simpleFoam | sed 's/^/  bounding-k events: /'
  grep -E 'Time = |continuity errors' log.simpleFoam | tail -4
  cd /root/aero || return 1
}

run_arm base   3  ""
run_arm corr10 10 ""
run_arm lim    10 "0.5"

echo "--- done ---"
