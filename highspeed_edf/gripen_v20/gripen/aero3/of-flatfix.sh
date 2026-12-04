#!/bin/bash
# The one-variable test: the identical `base` config that diverged, on the mesh
# whose two flat cells have been repaired. Everything else is held fixed so that
# a change in behaviour can only be attributed to those two cells.
#
# Reference points from the same config on the welded (unrepaired) mesh:
#   base   >1e5 t=11 (2.047e7)   >1e8 t=20 (1.513e8)  final 7.737e11  25 bounding-k
#
# The patch check is fail-closed: gmshToFoam makes every 2-D group `type patch`,
# and simpleFoam aborts at step 0 in nutWallFunction::checkType() if the wall is
# left that way, which reads as a divergence but is a setup error.
set -o pipefail
source /usr/lib/openfoam/openfoam2406/etc/bashrc 2>/dev/null

MSH=/mnt/d/ep-audit-evidence/gripen/aero3/gripen_aero_volume_flatfix.msh
CASE=/root/aero/flatfix
NEED_MB="${NEED_MB:-700}"
ENDT="${ENDT:-60}"

avail=$(awk '/MemAvailable/ {printf "%d", $2/1024}' /proc/meminfo)
echo "available: ${avail} MB (floor ${NEED_MB})"
[ "$avail" -lt "$NEED_MB" ] && { echo "REFUSING: low RAM"; exit 3; }

[ -f "$MSH" ] || { echo "REFUSING: mesh missing: $MSH"; exit 4; }

rm -rf "$CASE"; mkdir -p "$CASE/constant" "$CASE/system" "$CASE/0"
cd "$CASE" || exit 5

# The dictionaries must be in place BEFORE gmshToFoam: it constructs a Time, so
# it needs system/controlDict and dies with
#   cannot find file "<case>/system/controlDict"
# which looks like a mesh rejection but is just missing furniture.
echo "=== seed the case dictionaries (gmshToFoam needs controlDict)"
cp /root/aero/gripen_welded/system/fvSchemes system/ 2>/dev/null
cp /root/aero/gripen_welded/system/fvSolution system/ 2>/dev/null
cp /root/aero/gripen_welded/system/controlDict system/ 2>/dev/null
cp /root/aero/gripen_welded/constant/transportProperties constant/ 2>/dev/null
cp /root/aero/gripen_welded/constant/turbulenceProperties constant/ 2>/dev/null
for f in U p k omega nut; do cp "/root/aero/gripen_welded/0/$f" "0/$f" 2>/dev/null; done
for f in system/controlDict system/fvSchemes system/fvSolution; do
  [ -s "$f" ] || { echo "REFUSING: missing seed dictionary $f"; exit 8; }
done
echo "  seeds present"

echo "=== gmshToFoam"
gmshToFoam "$MSH" > log.gmshToFoam 2>&1
rc=$?
echo "  rc=$rc"
tail -3 log.gmshToFoam

[ -d constant/polyMesh ] || { echo "REFUSING: no polyMesh written"; exit 6; }

echo "=== retype aircraft -> wall (fail closed)"
python3 /mnt/c/kictmp/retype-patch.py constant/polyMesh/boundary aircraft wall
echo "  retype rc=$?"
python3 /mnt/c/kictmp/retype-patch.py constant/polyMesh/boundary aircraft wall > /dev/null 2>&1
echo "  idempotence rc=$? (3 = no change needed, correct)"

atype=$(awk '/^    aircraft$/{f=1} f&&/^        type /{print $2; exit}' constant/polyMesh/boundary | tr -d ';')
[ "$atype" = "wall" ] || { echo "REFUSING: aircraft type is '$atype' not 'wall'"; exit 7; }
echo "  aircraft type = $atype (ok)"

echo "=== copy the base config from the welded case"
cp /root/aero/gripen_welded/system/fvSchemes system/ 2>/dev/null
cp /root/aero/gripen_welded/system/fvSolution system/ 2>/dev/null
cp /root/aero/gripen_welded/system/controlDict system/ 2>/dev/null
cp /root/aero/gripen_welded/constant/transportProperties constant/ 2>/dev/null
cp /root/aero/gripen_welded/constant/turbulenceProperties constant/ 2>/dev/null
for f in U p k omega nut; do cp "/root/aero/gripen_welded/0/$f" "0/$f" 2>/dev/null; done

echo "=== force the base arm's settings, so this is identical to it"
# nNonOrthogonalCorrectors 3, laplacian Gauss linear corrected, endTime 60.
# The source fvSchemes writes each scheme dict on ONE line as
#   laplacianSchemes { default Gauss linear corrected; }
# so a regex that appends " }" to "…corrected;" produces a DOUBLED brace and every
# solver dies with "Unexpected '}' while reading dictionary entry" at line 12 —
# which reads like a mesh problem and is not. Replace the whole line instead.
python3 - <<'PY'
import re
p = "system/fvSolution"
t = open(p).read()
t = re.sub(r"nNonOrthogonalCorrectors\s+\d+;", "nNonOrthogonalCorrectors 3;", t)
open(p, "w").write(t)

p = "system/fvSchemes"
lines = open(p).read().splitlines(keepends=True)
out, replaced = [], 0
for ln in lines:
    if re.match(r"\s*laplacianSchemes\b", ln):
        indent = re.match(r"(\s*)", ln).group(1)
        out.append(f"{indent}laplacianSchemes {{ default Gauss linear corrected; }}\n")
        replaced += 1
    else:
        out.append(ln)
assert replaced == 1, f"expected 1 laplacianSchemes line, replaced {replaced}"
open(p, "w").writelines(out)

p = "system/controlDict"
t = open(p).read()
t = re.sub(r"^endTime\s+\S+;", "endTime 60;", t, flags=re.M)
t = re.sub(r"^writeInterval\s+\S+;", "writeInterval 1;", t, flags=re.M)
open(p, "w").write(t)
PY
echo "  correctors: $(awk '/nNonOrthogonalCorrectors/{print $2; exit}' system/fvSolution)"
echo "  laplacian:  $(grep -m1 laplacianSchemes system/fvSchemes)"
echo "  endTime:    $(awk '/^endTime/{print $2; exit}' system/controlDict)"

# A malformed dictionary must be caught HERE, with the parser's own message, and
# must never be reported as a mesh or solver result.
echo "=== dictionary sanity (checkMesh parses them before touching the mesh)"
checkMesh -allGeometry -allTopology > log.checkMesh 2>&1
cm_rc=$?
echo "  checkMesh rc=$cm_rc"
if grep -q "FOAM FATAL IO ERROR" log.checkMesh; then
  echo "  REFUSING: dictionary error, not a mesh result:"
  sed -n '/FOAM FATAL IO ERROR/,/^$/p' log.checkMesh | head -8
  exit 9
fi
grep -E "Failed [0-9]+ mesh checks|Mesh OK" log.checkMesh | head -2
grep -E "Max aspect ratio|Max skewness|highly skew|determinant < 0.001|interpolation weight|volume ratio" log.checkMesh | head -8

# the aircraft wall must be a wall BEFORE the run, re-checked after the copies
atype=$(awk '/^    aircraft$/{f=1} f&&/^        type /{print $2; exit}' constant/polyMesh/boundary | tr -d ';')
[ "$atype" = "wall" ] || { echo "REFUSING: aircraft type became '$atype'"; exit 7; }

echo "=== simpleFoam ($ENDT steps)"
ulimit -v 3000000
timeout 1800 simpleFoam > log.simpleFoam 2>&1
echo "  rc=$?"
grep -c "^Time = " log.simpleFoam | sed 's/^/  steps: /'
echo -n "  final Time: "; grep "^Time = " log.simpleFoam | tail -1
echo -n "  bounding-k: "; grep -c "bounding k" log.simpleFoam
grep "sum local" log.simpleFoam | tail -1
echo "=== done"
