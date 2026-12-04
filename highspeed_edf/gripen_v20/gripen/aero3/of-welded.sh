#!/bin/bash
# The decisive experiment: does the welded mesh give a real freestream?
#
# Hypothesis: six 3.2 um sliver cells at one point on the surface are what
# poisoned potentialFoam's field. msh-weld.py moved ONE interior node by 0.4 mm,
# eliminated all six, conserved total volume to 2.8e-14 m3, and left the wetted
# surface untouched. If the hypothesis is right, potentialFoam now converges to a
# field that carries 83.9 m/s. If not, the slivers were not the cause.
#
# Lesson from the last attempt: do NOT pass an absolute -case path. OpenFOAM
# normalises $HOME, which here is /mnt/c/Users/Darsh Gupta with a space, and dies
# on fileName::stripInvalid() before touching the mesh. cd into the case and use
# a relative mesh path, exactly as of-convert.sh does.
set -o pipefail
source /usr/lib/openfoam/openfoam2406/etc/bashrc 2>/dev/null

SRC_CASE=/root/aero/gripen_case
NEW=/root/aero/gripen_welded
MSH=/mnt/d/ep-audit-evidence/gripen/aero3/gripen_aero_volume_welded.msh
NEED_MB="${NEED_MB:-600}"

avail=$(awk '/MemAvailable/ {printf "%d", $2/1024}' /proc/meminfo)
echo "available: ${avail} MB (floor ${NEED_MB})"
[ "$avail" -lt "$NEED_MB" ] && { echo "REFUSING: low RAM"; exit 3; }
[ -f "$MSH" ] || { echo "REFUSING: no welded mesh at $MSH"; exit 4; }
echo "welded mesh: $(stat -c %s "$MSH") bytes"

# fresh copy of the WORKING case (it already has the Phi solver entry)
rm -rf "$NEW"
mkdir -p "$NEW"
cp -r "$SRC_CASE/0"        "$NEW/0"
cp -r "$SRC_CASE/constant" "$NEW/constant"
cp -r "$SRC_CASE/system"   "$NEW/system"
# drop the old solution and old mesh, keep the dictionaries
find "$NEW" -maxdepth 1 -type d -regex '.*/[0-9][0-9.]*$' ! -name 0 -exec rm -rf {} +
rm -rf "$NEW/constant/polyMesh"
mkdir -p "$NEW/constant/triSurface"
cp "$MSH" "$NEW/constant/triSurface/welded.msh" || { echo "FAIL copy mesh"; exit 5; }

cd "$NEW" || exit 6
echo "--- gmshToFoam (relative path, cwd = case) ---"
timeout 900 gmshToFoam constant/triSurface/welded.msh > log.gmshToFoam 2>&1
rc=$?
echo "gmshToFoam rc=$rc"
grep -iE 'cells|patch|error|fatal|Making' log.gmshToFoam | head -14
[ -f constant/polyMesh/owner ] || { echo "NO MESH WRITTEN"; tail -20 log.gmshToFoam; exit 7; }
echo "polyMesh: $(du -sh constant/polyMesh | cut -f1)"

# retype the aircraft patch to wall (gmshToFoam makes every 2-D group a patch)
python3 - constant/polyMesh/boundary <<'PY'
import re, sys
p = sys.argv[1]
t = open(p).read()
# each patch block looks like:  name\n{\n type X;\n ...\n}
out, n = [], 0
for blk in re.split(r'(?m)(?=^\s*\w+\s*$\n\{)', t):
    if re.match(r'^\s*aircraft\s*$\n\{', blk):
        blk2 = re.sub(r'(\n\s*type\s+)\w+;', r'\1wall;', blk, count=1)
        if blk2 != blk:
            n += 1
        blk = blk2
    out.append(blk)
open(p, 'w').write(''.join(out))
print(f"retyped {n} aircraft block(s) to wall")
PY
grep -A4 '^aircraft$' constant/polyMesh/boundary | head -6

echo "--- potentialFoam ---"
timeout 1200 potentialFoam -noFunctionObjects > log.potentialFoam 2>&1
prc=$?
echo "potentialFoam rc=$prc"
grep -E 'Continuity error|Interpolated velocity|FOAM FATAL|ExecutionTime|Solving for Phi' \
    log.potentialFoam | head -10
if [ -f 0/U ]; then
  ls -la 0/U
  cp 0/U /mnt/c/kictmp/u_dump/welded_U && echo "copied welded_U"
fi
echo "--- done ---"
exit 0