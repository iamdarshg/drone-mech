#!/bin/bash
# Does the boundary-condition PAIR explain why potentialFoam gives 0.77 m/s instead
# of 83.9 m/s?
#
# After welding the six slivers, the catastrophic 2.98e7 m/s cell went away
# (max fell to 1.13e3) but the field median was still 0.77 m/s, not 83.9. So the
# slivers were A cause of catastrophe, not THE reason there is no freestream.
#
# The case pairs U: inletOutlet with p: freestreamPressure. That pair is
# self-referential for potential flow: inletOutlet decides fixed-value vs
# zero-gradient from the local flux direction, and the flux is what potentialFoam
# is solving for. $FOAM_SRC .../derived/ contains `freestream`, which is built for
# exactly this: it applies a known freestream direction and switches on the
# boundary-normal component of it, with no dependence on the solve.
#
# Three arms, same mesh, same everything else. Each is one potentialFoam run
# (~11 s on this mesh), bounded and gated.
set -o pipefail
source /usr/lib/openfoam/openfoam2406/etc/bashrc 2>/dev/null

BASE=/root/aero/gripen_welded        # welded mesh + welded 0/U, the good start
OUT=/root/aero/bc_arms
NEED_MB="${NEED_MB:-600}"

avail=$(awk '/MemAvailable/ {printf "%d", $2/1024}' /proc/meminfo)
echo "available: ${avail} MB (floor ${NEED_MB})"
[ "$avail" -lt "$NEED_MB" ] && { echo "REFUSING: low RAM"; exit 3; }
[ -d "$BASE" ] || { echo "REFUSING: no base case"; exit 4; }
rm -rf "$OUT"; mkdir -p "$OUT"

# Write a 0/U and 0/p for one arm, from the case's own templates so nothing else
# changes.
make_arm () {
  local arm="$1" ubc="$2" pbc="$3"
  local d="$OUT/$arm"
  rm -rf "$d"; mkdir -p "$d"
  cp -r "$BASE/constant" "$d/constant"
  cp -r "$BASE/system"   "$d/system"
  mkdir -p "$d/0"
  # phi and the turbulence fields only matter to potentialFoam as pass-through,
  # but it will not run without them present in 0/
  for f in phi k omega nut; do
    [ -f "$BASE/0/$f" ] && cp "$BASE/0/$f" "$d/0/$f"
  done
  python3 - "$BASE/0/U" "$d/0/U" "$ubc" <<'PY'
import sys
src, dst, kind = sys.argv[1], sys.argv[2], sys.argv[3]
t = open(src).read()
head, sep, tail = t.partition('boundaryField')
# keep the FoamFile header and the internalField, replace only the farfield block
import re
if kind == 'freestream':
    newff = ('\n{\n        type            freestream;\n'
             '        freestreamValue uniform (83.9 0 0);\n    }\n')
else:
    newff = ('\n{\n        type            inletOutlet;\n'
             '        inletValue      uniform (83.9 0 0);\n'
             '        value           uniform (83.9 0 0);\n    }\n')
# replace the farfield entry (name may be followed by { or a one-liner)
t2 = re.sub(r'(\n    farfield\s*)\{[^}]*\}', r'\1' + newff.strip('\n'), t, count=1)
if t2 == t:
    t2 = re.sub(r'(\n    farfield\s*)\n?\{', r'\1{', t, count=1)
open(dst, 'w').write(t2)
PY
  python3 - "$BASE/0/p" "$d/0/p" "$pbc" <<'PY'
import sys, re
src, dst, kind = sys.argv[1], sys.argv[2], sys.argv[3]
t = open(src).read()
if kind == 'fixedValue':
    newff = '\n{\n        type            fixedValue;\n        value           uniform 0;\n    }\n'
else:
    newff = ('\n{\n        type            freestreamPressure;\n'
             '        freestreamValue uniform 0;\n    }\n')
t2 = re.sub(r'(\n    farfield\s*)\{[^}]*\}', r'\1' + newff.strip('\n'), t, count=1)
open(dst, 'w').write(t2)
PY
  echo "--- arm $arm: U farfield = $ubc, p farfield = $pbc ---"
  grep -A4 '^    farfield' "$d/0/U" | head -5
  grep -A3 '^    farfield' "$d/0/p" | head -4
  ( cd "$d" && timeout 900 potentialFoam -noFunctionObjects > log.potentialFoam 2>&1 )
  local rc=$?
  echo "  rc=$rc"
  grep -E 'Continuity error|Interpolated velocity|FOAM FATAL' log.potentialFoam 2>/dev/null | head -3 \
    || grep -E 'Continuity error|Interpolated velocity|FOAM FATAL' "$d/log.potentialFoam" | head -3
  if [ -f "$d/0/U" ]; then cp "$d/0/U" "/mnt/c/kictmp/u_dump/arm_${arm}_U"; fi
}

make_arm inletOutlet  inletOutlet freestreamPressure
make_arm freestream   freestream freestreamPressure
make_arm fsfixedp     freestream fixedValue

echo "--- done ---"
exit 0