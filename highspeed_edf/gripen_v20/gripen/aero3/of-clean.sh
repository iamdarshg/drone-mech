#!/bin/bash
# The one experiment that has never been run: potentialFoam with NO inherited flux.
#
# Why this and not another BC sweep: potentialFoam.C ends with
#     U = fvc::reconstruct(phi);
# so U is an OUTPUT. The solve is driven by phi, and createPhi.H says phi is
# "Generated from p (if present) or U if not present". The case carries a 0/phi
# written by the earlier poisoned run, so every run so far -- including the
# welded-mesh one -- read that file instead of deriving a fresh flux. Three
# farfield arms producing byte-identical 0/U is the proof: they varied an input
# that is not an input.
#
# Nothing changes except the presence of 0/phi and 0/Phi. Same mesh, same BCs,
# same solver settings. If the fresh field still is not a freestream, the mesh or
# the BC set is at fault. If it IS a freestream, every earlier verdict about the
# mesh was measuring my own leftover file.
#
# Two arms, because "delete the file" has two plausible meanings:
#   clean  - no 0/phi at all; potentialFoam derives phi from U (uniform 83.9)
#   force  - no 0/phi, and 0/U forced back to uniform (83.9 0 0) first
# The second arm also undoes the non-uniform U that the poisoned run wrote, so it
# is the true "from scratch" case.
set -o pipefail
source /usr/lib/openfoam/openfoam2406/etc/bashrc 2>/dev/null

BASE=/root/aero/gripen_welded
OUT=/root/aero/clean
NEED_MB="${NEED_MB:-600}"
FREESTREAM="uniform (83.9 0 0)"

avail=$(awk '/MemAvailable/ {printf "%d", $2/1024}' /proc/meminfo)
echo "available: ${avail} MB (floor ${NEED_MB})"
[ "$avail" -lt "$NEED_MB" ] && { echo "REFUSING: low RAM"; exit 3; }

rm -rf "$OUT"; mkdir -p "$OUT"

run_arm () {
  local name="$1" force_u="$2"
  local C="$OUT/$name"
  rm -rf "$C"; mkdir -p "$C"
  cp -r "$BASE/0"        "$C/0"
  cp -r "$BASE/constant" "$C/constant"
  cp -r "$BASE/system"   "$C/system"
  # drop every time directory except 0, so no old solution leaks in
  find "$C" -maxdepth 1 -type d -regex '.*/[0-9][0-9.]*$' ! -name 0 -exec rm -rf {} +

  # THE POINT: remove the inherited flux so potentialFoam must derive it
  rm -f "$C/0/phi" "$C/0/Phi"
  echo "[$name] 0/phi present after delete: $( [ -e "$C/0/phi" ] && echo YES || echo no )"

  if [ "$force_u" = "1" ]; then
    # rewrite 0/U internalField to the freestream, keeping the patch entries
    python3 - "$C/0/U" "$FREESTREAM" <<'PY'
import re, sys
p, fs = sys.argv[1], sys.argv[2]
t = open(p).read()
new, n = re.subn(r'internalField\s+[^;]*;', f'internalField   {fs};', t, count=1)
if n != 1:
    print("FAIL: could not rewrite internalField"); sys.exit(1)
open(p, 'w').write(new)
print("0/U internalField forced to", fs)
PY
    [ $? -ne 0 ] && { echo "[$name] FAILED rewriting U"; return 1; }
  fi

  cd "$C" || return 1
  timeout 1200 potentialFoam -noFunctionObjects > log.potentialFoam 2>&1
  local rc=$?
  echo "[$name] potentialFoam rc=$rc"
  grep -E 'Continuity error|Interpolated velocity|FOAM FATAL|ExecutionTime|Solving for Phi' \
       log.potentialFoam | head -8
  if [ -f 0/U ]; then
    cp 0/U "/mnt/c/kictmp/u_dump/clean_${name}_U" && echo "[$name] saved clean_${name}_U"
  else
    echo "[$name] NO 0/U WRITTEN"
  fi
  cd /root/aero || return 1
  return 0
}

run_arm clean 0
run_arm force 1

echo "--- done ---"
