#!/bin/bash
# The empty-box test: same solver config, same boundary TYPES, no aircraft.
#
# Everything below the surface has now been ruled out by reading source or by
# measurement:
#   * orientation  - measured, freestream is along the fuselage
#   * watertight   - measured, 0 boundary edges, consistent winding
#   * slivers      - repaired, and the peak cell speed fell 26,000x without
#                    producing a freestream, so they were not the cause
#   * U boundary conditions - measured, three arms byte-identical, because
#                    potentialFoam writes U = fvc::reconstruct(phi)
#   * 0/phi        - measured, dead: potentialFoam's createFields.H zeroes U's
#                    internal field and builds phi as NO_READ, so no inherited
#                    field is read.  Both "clean start" arms agreed exactly.
#
# What has NOT been tested is whether this case can sustain a uniform stream AT
# ALL. That is what this does: a plain blockMesh box of the same dimensions, the
# same patch types, the same fvSchemes/fvSolution/relaxation, and nothing in the
# middle. No walls, so no wall functions.
#
# If the empty box diverges too  -> the BC set or solver config is wrong, and
#                                   every conclusion drawn from the aircraft runs
#                                   is worthless.
# If the empty box stays uniform -> the BC set and solver config are fine, and
#                                   the aircraft surface mesh is what breaks it.
#
# This is cheap on purpose: ~36k cells against 307k, so it also tells us whether
# the answer scales with cell count.
set -o pipefail
source /usr/lib/openfoam/openfoam2406/etc/bashrc 2>/dev/null

BASE=/root/aero/gripen_welded
OUT=/root/aero/emptybox
NEED_MB="${NEED_MB:-500}"

avail=$(awk '/MemAvailable/ {printf "%d", $2/1024}' /proc/meminfo)
echo "available: ${avail} MB (floor ${NEED_MB})"
[ "$avail" -lt "$NEED_MB" ] && { echo "REFUSING: low RAM"; exit 3; }

rm -rf "$OUT"; mkdir -p "$OUT/0" "$OUT/constant" "$OUT/system"

# --- mesh: same bounding box as the aircraft case, uniform, no grading ---
# x: -3.202 .. 3.198 (6.400 m), y: -2.538 .. 2.658 (5.196), z: -2.826 .. 2.826 (5.652)
cat > "$OUT/system/blockMeshDict" <<'EOF'
FoamFile { version 2.0; format ascii; class dictionary; object blockMeshDict; }
convertToMeters 1;
vertices
(
    (-3.202 -2.538 -2.826)
    ( 3.198 -2.538 -2.826)
    ( 3.198  2.658 -2.826)
    (-3.202  2.658 -2.826)
    (-3.202 -2.538  2.826)
    ( 3.198 -2.538  2.826)
    ( 3.198  2.658  2.826)
    (-3.202  2.658  2.826)
);
blocks
(
    hex (0 1 2 3 4 5 6 7) (40 32 36) simpleGrading (1 1 1)
);
edges ();
boundary
(
    // ONE patch holding all six outer faces, exactly as the aircraft case has
    // one `farfield` patch holding all six box faces.
    farfield
    {
        type patch;
        faces
        (
            (0 3 2 1) (4 5 6 7)
            (0 1 5 4) (2 3 7 6)
            (1 2 6 5) (0 4 7 3)
        );
    }
);
mergePatchPairs ();
EOF

# --- fields: identical patch TYPES to the aircraft case, no walls ---
mk_u () { cat > "$OUT/0/U" <<'EOF'
FoamFile { version 2.0; format ascii; class volVectorField; object U; }
dimensions [0 1 -1 0 0 0 0];
internalField   uniform (83.9 0 0);
boundaryField
{
    farfield { type inletOutlet; inletValue uniform (83.9 0 0); value uniform (83.9 0 0); }
}
EOF
}
mk_p () { cat > "$OUT/0/p" <<'EOF'
FoamFile { version 2.0; format ascii; class volScalarField; object p; }
dimensions [0 2 -2 0 0 0 0];
internalField   uniform 0;
boundaryField
{
    farfield { type freestreamPressure; freestreamValue uniform 0; }
}
EOF
}
mk_k () { cat > "$OUT/0/k" <<'EOF'
FoamFile { version 2.0; format ascii; class volScalarField; object k; }
dimensions [0 2 -2 0 0 0 0];
internalField   uniform 1e-3;
boundaryField
{
    farfield { type inletOutlet; inletValue uniform 1e-3; value uniform 1e-3; }
}
EOF
}
mk_omega () { cat > "$OUT/0/omega" <<'EOF'
FoamFile { version 2.0; format ascii; class volScalarField; object omega; }
dimensions [0 0 -1 0 0 0 0];
internalField   uniform 10;
boundaryField
{
    farfield { type inletOutlet; inletValue uniform 10; value uniform 10; }
}
EOF
}
mk_nut () { cat > "$OUT/0/nut" <<'EOF'
FoamFile { version 2.0; format ascii; class volScalarField; object nut; }
dimensions [0 2 -1 0 0 0 0];
internalField   uniform 0;
boundaryField
{
    farfield { type calculated; value uniform 0; }
}
EOF
}
mk_u; mk_p; mk_k; mk_omega; mk_nut

cp "$BASE/constant/transportProperties"    "$OUT/constant/" 2>/dev/null
cp "$BASE/constant/turbulenceProperties"   "$OUT/constant/" 2>/dev/null
cp "$BASE/system/fvSchemes"                "$OUT/system/"   2>/dev/null
cp "$BASE/system/fvSolution"               "$OUT/system/"   2>/dev/null

# controlDict: the SAME run-1 configuration (linearUpwind, U 0.9 / p 0.7) so the
# comparison is like-for-like with attempt 1, which diverged at t=22.
cat > "$OUT/system/controlDict" <<'EOF'
FoamFile { version 2.0; format ascii; class dictionary; object controlDict; }
application     simpleFoam;
startFrom       startTime;
startTime       0;
stopAt          endTime;
endTime         200;
deltaT          1;
writeControl    timeStep;
writeInterval   100;
purgeWrite      0;
writeFormat     ascii;
writePrecision  8;
writeCompression off;
timeFormat      general;
timePrecision   6;
runTimeModifiable true;
functions
{
    forces
    {
        type            forces;
        libs            ("libforces.so");
        writeControl    timeStep;
        writeInterval   1;
        patches         ();
        rho             rhoInf;
        rhoInf          1.225;
        CofR            (0 0 0);
    }
}
EOF

cd "$OUT" || exit 1
echo "--- blockMesh ---"
timeout 300 blockMesh > log.blockMesh 2>&1
echo "blockMesh rc=$?"
grep -E 'nCells|FOAM FATAL|error' log.blockMesh | head -5
[ -f constant/polyMesh/owner ] || { echo "NO MESH"; tail -20 log.blockMesh; exit 7; }
echo "cells: $(awk '/nCells/{print $NF}' log.blockMesh | head -1)"

echo "--- checkMesh ---"
timeout 300 checkMesh > log.checkMesh 2>&1
grep -E 'Failed|Mesh OK|non-orthogonality|high aspect' log.checkMesh | head -6

echo "--- simpleFoam (same config as attempt 1, 200 iters) ---"
timeout 1800 simpleFoam -noFunctionObjects > log.simpleFoam 2>&1
echo "simpleFoam rc=$?"

echo "--- first and last continuity ---"
grep -E 'Time = |continuity errors' log.simpleFoam | head -6
echo "   ..."
grep -E 'Time = |continuity errors' log.simpleFoam | tail -6

echo "--- did U stay uniform? ---"
if [ -d 200 ]; then
  cp 200/U /mnt/c/kictmp/u_dump/emptybox_U && echo "saved emptybox_U"
else
  LAST=$(ls -d [0-9]* 2>/dev/null | sort -g | tail -1)
  echo "latest time dir: $LAST"
  [ -n "$LAST" ] && [ -f "$LAST/U" ] && cp "$LAST/U" "/mnt/c/kictmp/u_dump/emptybox_U" && echo "saved emptybox_U from $LAST"
fi
echo "--- done ---"
