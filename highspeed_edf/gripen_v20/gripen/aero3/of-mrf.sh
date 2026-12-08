#!/bin/bash
# A REAL MRF (multiple reference frame) run of the stage-1 EDF rotor.
#
# WHAT THIS IS
#   The stage-1 blade surface from edf2/geometry/stage1_blade.stl, replicated 8
#   times into a full annulus between the hub (r 13 mm) and the casing (r 46 mm).
#   A cylindrical cellZone holding the blades rotates at omega in the MRF frame
#   while inlet/outlet stay fixed. This gives steady rotor torque and pressure
#   rise. It is NOT a sliding-mesh transient and does not resolve blade-passing
#   unsteadiness -- which is exactly why its numbers are compared against the
#   strip model instead of being trusted alone.
#
# WHY THE FULL ANNULUS AND NOT A SINGLE 45-DEGREE PASSAGE
#   One passage would be 8x cheaper and is the better case, but it needs cyclic
#   patches interacting correctly with the snappy output and the cellZone. The
#   full annulus is the robust first step; the passage is the follow-up once
#   this baseline agrees with the strip model.
#
# RESOURCES, BOUNDED BEFORE LAUNCH
#   The distro has ~2.3 GB total. Base mesh is 48x18x56 = 48,384 cells and
#   snappy is capped at 260,000; every solver call is wrapped in `timeout` and
#   `ulimit -v`, and the script refuses to start under NEED_MB.
set -o pipefail
source /usr/lib/openfoam/openfoam2406/etc/bashrc 2>/dev/null

CASE="${CASE:-/root/aero/mrf1}"
STL_IN="${STL_IN:-/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2/geometry/stage1_blade.stl}"
NBLADE=8
# SIGN OF OMEGA IS LOAD-BEARING. In this case axis is +z and the flow is +z.
# With omega = +4765.7 the relative wind at theta=0 is (0, -omega*r, Va), which
# points 122..144 deg measured from +y -- roughly 87 deg OFF the blade chord, so
# the blade is dragged backwards. That is not a subtlety: it converged to a
# TURBINE-like state where the pressure FELL from 25.05 kPa at the inlet to 0 at
# the outlet and the rotor felt +194 N of axial force in the flow direction.
# Work on the flow needs the relative inflow angle BELOW the pitch:
#   omega = -4765.7  ->  alpha = +2.98 deg at the root, -0.99 at ~0.8 span,
# which brackets the design incidence (alpha_root 3.0, alpha_tip 1.0).
OMEGA="${OMEGA:--4765.7}"     # rad/s, NEGATIVE (see above); 45500 rpm, stage 1
#
# This default is negative on purpose. The sign was + for one converged run and
# that run was invalid; the value is now fixed at the source rather than being
# passed in, so a re-run cannot silently reintroduce the wrong handedness.
VA="${VA:-149.77}"            # m/s, velocity AT THE ROTOR PLANE at 350 km/h
#
# VA is the ROTOR-PLANE velocity, not the inlet-patch velocity. The inlet patch
# is the full duct (0.006688 m2) while the rotor annulus is 0.005611 m2, so
# forcing VA at the inlet makes the rotor see 178.5 m/s -- 19 % too fast, and
# 19 % of section velocity is 7-8 deg of incidence. The inlet is therefore
# scaled by the area ratio. This was measured, not assumed: the first run
# reported sum(inlet) of phi = 1.001686 m3/s = 149.77 m/s over the INLET area.

NEED_MB="${NEED_MB:-700}"
END_TIME="${END_TIME:-900}"
MAX_CELLS="${MAX_CELLS:-260000}"
NTH="${NTH:-48}"
NR="${NR:-18}"
# NZ was 56, which set a 2.52 mm axial cell over the old 141.4 mm domain. With the
# duct extended to 1 D either side (203.0 mm) the same resolution needs 80, which
# costs 69,120 base cells instead of 48,384. Stated rather than silently coarsened:
# keeping NZ=56 would have stretched the axial cell to 3.62 mm, i.e. it would have
# bought duct room by paying for it in resolution.
NZ="${NZ:-80}"

avail=$(awk '/MemAvailable/ {printf "%d", $2/1024}' /proc/meminfo)
echo "MemAvailable ${avail} MB (floor ${NEED_MB})"
if [ "$avail" -lt "$NEED_MB" ]; then echo "REFUSING: low RAM"; exit 3; fi
[ -f "$STL_IN" ] || { echo "MISSING STL $STL_IN"; exit 4; }

rm -rf "$CASE"; mkdir -p "$CASE"/0 "$CASE"/constant/triSurface "$CASE"/system

# ---------------------------------------------------------------------------
# 1. wrap the blade into a cylinder and replicate it 8 times
#
# The generator emits (radius_mm, tangential_mm, axial_mm). An annulus needs
# (X, Y, Z) with Z the axis, so a tangential offset y at radius r becomes an
# angle y/r about Z. This is a genuine cylindrical WRAP; translating instead
# would leave the blade's pitch varying wrongly with radius.
# ---------------------------------------------------------------------------
echo "--- building the 8-blade annulus ---"
python3 - "$STL_IN" "$CASE/constant/triSurface/rotor.stl" "$NBLADE" <<'PY'
import math, struct, sys

src, dst, nblade = sys.argv[1], sys.argv[2], int(sys.argv[3])


def read_stl(path):
    with open(path, 'rb') as fh:
        blob = fh.read()
    n = struct.unpack('<I', blob[80:84])[0]
    if len(blob) == 84 + 50 * n:
        tris = []
        for i in range(n):
            v = struct.unpack('<12fH', blob[84 + 50 * i: 84 + 50 * (i + 1)])
            tris.append([(v[3], v[4], v[5]), (v[6], v[7], v[8]),
                         (v[9], v[10], v[11])])
        return tris, 'binary'
    tris, cur = [], []
    with open(path, 'r', errors='ignore') as fh:
        for line in fh:
            p = line.split()
            if p and p[0] == 'vertex':
                cur.append(tuple(float(x) for x in p[1:4]))
                if len(cur) == 3:
                    tris.append(cur)
                    cur = []
    return tris, 'ascii'


tris, kind = read_stl(src)
print("blade: %d triangles (%s)" % (len(tris), kind))

S = 0.001


def wrap(pt, phi):
    r_mm, y_mm, z_mm = pt
    r = r_mm * S
    th = (y_mm * S) / r + phi
    return (r * math.cos(th), r * math.sin(th), z_mm * S)


out = []
for j in range(nblade):
    phi = 2.0 * math.pi * j / nblade
    for t in tris:
        out.append([wrap(p, phi) for p in t])

rs = [math.hypot(p[0], p[1]) for t in out for p in t]
zs = [p[2] for t in out for p in t]
print("RADIUS %.6f %.6f" % (min(rs), max(rs)))
print("AXIAL %.6f %.6f" % (min(zs), max(zs)))

with open(dst, 'w') as fh:
    fh.write("solid rotor\n")
    for t in out:
        fh.write("facet normal 0 0 0\nouter loop\n")
        for p in t:
            fh.write("vertex %.9f %.9f %.9f\n" % p)
        fh.write("endloop\nendfacet\n")
    fh.write("endsolid rotor\n")
PY

read -r RMIN RMAX ZMIN ZMAX <<< "$(python3 - "$CASE/constant/triSurface/rotor.stl" <<'PY'
import math, sys
rmin, rmax, zmin, zmax = 1e9, 0.0, 1e9, -1e9
with open(sys.argv[1]) as fh:
    for line in fh:
        p = line.split()
        if p and p[0] == 'vertex':
            x, y, z = float(p[1]), float(p[2]), float(p[3])
            r = math.hypot(x, y)
            rmin = min(rmin, r); rmax = max(rmax, r)
            zmin = min(zmin, z); zmax = max(zmax, z)
print("%.6f %.6f %.6f %.6f" % (rmin, rmax, zmin, zmax))
PY
)"
echo "surface radii $RMIN .. $RMAX m, axial $ZMIN .. $ZMAX m"
if [ -z "$RMIN" ]; then echo "FAILED to read the wrapped surface"; exit 5; fi

# axial domain: parameterised, because the old hard-coded 50 mm / 75 mm was a
# MESH decision that I had been misreading as an airframe limit.
#
# Measured 2026-12-08: the airframe is 1.35 m long and, with the two ducts running
# side by side along the fuselage, each duct can have the full axial length. The
# station list a duct actually wants at D = 92 mm is 0.5 D lip + 1.0 D inlet +
# 0.37 D stack + 1.0 D diffuser + 0.4 D nozzle = 3.27 D = 300.7 mm. The old case
# was 141.4 mm total (1.54 D), so it was 159 mm short and the inlet and outlet
# were sitting inside the rotor's own influence. The airframe was never the limit.
#
# Defaults below give 1 D upstream and 1 D downstream of the blade row, with D
# taken from the surface itself, so the duct is fed and exhausted properly.
D_REF="${D_REF:-0.092}"                 # duct inner diameter, m
Z_UP="${Z_UP:-}"                        # upstream room, m (default 1.0 D)
Z_DN="${Z_DN:-}"                        # downstream room, m (default 1.0 D)
[ -z "$Z_UP" ] && Z_UP="$D_REF"
[ -z "$Z_DN" ] && Z_DN="$D_REF"
Z0=$(python3 -c "print(round($ZMIN - $Z_UP, 6))")
Z1=$(python3 -c "print(round($ZMAX + $Z_DN, 6))")
ZMID=$(python3 -c "print(round(0.5*($Z0+$Z1), 6))")
echo "axial room: ${Z_UP} m up, ${Z_DN} m down ($(python3 -c "print(round(($Z_UP)/$D_REF,2))") D / $(python3 -c "print(round(($Z_DN)/$D_REF,2))") D at D=$D_REF)"
# CASE RADIUS = blade tip + a REAL tip clearance.
#
# The first two runs used max(RMAX, 0.046)+0.002, i.e. a 4.20 mm gap on a
# 21.9 mm tip chord. That is 19.2 % of chord where a printed EDF runs 0.3-0.5 %,
# so the leakage area was 20.6 % of the annulus: a fifth of the flow bypassed
# the blades without doing any work. It was 48x too large and it is the single
# biggest reason the solved thrust bore no relation to the strip model.
TIPCLEAR="${TIPCLEAR:-0.0012}"      # 1.2 mm = 5.5 % of the 21.9 mm tip chord
R_CAS=$(python3 -c "print(round($RMAX + $TIPCLEAR, 6))")
echo "casing radius $R_CAS m -> tip gap $(python3 -c "print(round(($R_CAS-$RMAX)*1000,3))") mm ($(python3 -c "print(round(100*($R_CAS-$RMAX)/0.0219,2))") % of tip chord)"
# THE MRF ZONE MUST BE WIDER THAN THE BLADE ROW.
#
# It used to span exactly the blade's own z-range (0.0183 m = 0.83 chords) and
# contained 67 % of every cell in the domain. In an MRF case the frame has to
# cover the region where the blade does its work; if the wake is recovered in
# cells that have no omega, the swirl is turned but nothing converts it to
# pressure rise, and the solved thrust collapses. Extend it a full chord ahead
# of the leading edge and 0.6 chord behind the trailing edge.
ZONE_AHEAD="${ZONE_AHEAD:-0.022}"
ZONE_BEHIND="${ZONE_BEHIND:-0.013}"
ZR0=$(python3 -c "print(round($ZMIN - $ZONE_AHEAD, 6))")
ZR1=$(python3 -c "print(round($ZMAX + $ZONE_BEHIND, 6))")
echo "MRF zone z $ZR0 .. $ZR1 ($(python3 -c "print(round($ZR1-$ZR0,4))") m = $(python3 -c "print(round(($ZR1-$ZR0)/0.0219,2))") tip chords)"
# the rotating zone must still sit inside the domain
if python3 -c "import sys; sys.exit(0 if $ZR0 > $Z0 and $ZR1 < $Z1 else 1)"; then
  echo "MRF zone is inside the domain"
else
  echo "WARNING: MRF zone reaches the domain boundary; extending the domain instead"
  Z0=$(python3 -c "print(round(min($Z0, $ZR0 - 0.020), 6))")
  Z1=$(python3 -c "print(round(max($Z1, $ZR1 + 0.020), 6))")
  ZMID=$(python3 -c "print(round(0.5*($Z0+$Z1), 6))")
  echo "domain extended to z $Z0 .. $Z1"
fi
echo "domain: z $Z0 .. $Z1, casing radius $R_CAS m"
# inlet velocity from the annulus/duct area ratio, computed now that the
# extents are known (see note at the VA definition)
VA_IN=$(python3 - "$RMIN" "$RMAX" "$R_CAS" "$VA" <<'PYVA'
import math, sys
rmin, rmax, rcas, va = (float(x) for x in sys.argv[1:5])
a_ann = math.pi * (rmax ** 2 - rmin ** 2)
a_duct = math.pi * (rcas ** 2 - rmin ** 2)
print(round(va * a_ann / a_duct, 4))
PYVA
)
echo "rotor-plane Va $VA m/s -> inlet $VA_IN m/s (area ratio annulus/duct)"

# ---------------------------------------------------------------------------
# 2. base annulus mesh, all 48 blocks explicitly, faces named
# ---------------------------------------------------------------------------
python3 - "$CASE/system/blockMeshDict" 0.013 "$R_CAS" "$Z0" "$Z1" "$NTH" "$NR" "$NZ" <<'PY'
import math, sys

path = sys.argv[1]
r0, r1 = float(sys.argv[2]), float(sys.argv[3])
z0, z1 = float(sys.argv[4]), float(sys.argv[5])
nth, nr, nz = int(sys.argv[6]), int(sys.argv[7]), int(sys.argv[8])

# vertex layout: [z plane][ring][k]
#   plane 0 = z0, plane 1 = z1 ; ring 0 = hub, ring 1 = casing
def vid(plane, ring, k):
    return plane * 2 * nth + ring * nth + k


verts = []
for plane, z in ((0, z0), (1, z1)):
    for ring, r in ((0, r0), (1, r1)):
        for k in range(nth):
            th = 2.0 * math.pi * k / nth
            verts.append((r * math.cos(th), r * math.sin(th), z))

with open(path, 'w') as fh:
    fh.write("""FoamFile
{
    version 2.0;
    format ascii;
    class dictionary;
    object blockMeshDict;
}
convertToMeters 1;
vertices
(
""")
    for v in verts:
        fh.write("    (%.9f %.9f %.9f)\n" % v)
    fh.write(");\nblocks\n(\n")
    for k in range(nth):
        k2 = (k + 1) % nth
        # hex ordering: bottom face CCW (hub->casing at z0), then the same at z1
        b00, b10 = vid(0, 0, k), vid(0, 1, k)
        b11, b01 = vid(0, 1, k2), vid(0, 0, k2)
        t00, t10 = vid(1, 0, k), vid(1, 1, k)
        t11, t01 = vid(1, 1, k2), vid(1, 0, k2)
        fh.write("    hex (%d %d %d %d %d %d %d %d) (%d %d %d) "
                 "simpleGrading (1 1 1)\n"
                 % (b00, b10, b11, b01, t00, t10, t11, t01, nr, 1, nz))
    fh.write(");\nboundary\n(\n")

    def faces(which):
        rows = []
        for k in range(nth):
            k2 = (k + 1) % nth
            if which == 'inlet':
                rows.append((vid(0, 0, k), vid(0, 1, k), vid(0, 1, k2), vid(0, 0, k2)))
            elif which == 'outlet':
                rows.append((vid(1, 0, k), vid(1, 1, k), vid(1, 1, k2), vid(1, 0, k2)))
            elif which == 'hub':
                rows.append((vid(0, 0, k), vid(0, 0, k2), vid(1, 0, k2), vid(1, 0, k)))
            elif which == 'casing':
                rows.append((vid(0, 1, k), vid(0, 1, k2), vid(1, 1, k2), vid(1, 1, k)))
        return rows

    for which, kind in (('inlet', 'patch'), ('outlet', 'patch'),
                        ('hub', 'wall'), ('casing', 'wall')):
        fh.write("    %s\n    {\n        type %s;\n        faces\n        (\n"
                 % (which, kind))
        for row in faces(which):
            fh.write("            (%d %d %d %d)\n" % row)
        fh.write("        );\n    }\n")
    fh.write(");\nmergePatchPairs ();\n")
PY

# ---------------------------------------------------------------------------
# 3. boundary fields. The `rotor` patch does not exist until snappy runs, so
#    these dictionaries are complete for both the base and the final mesh.
# ---------------------------------------------------------------------------
cat > "$CASE/0/U" <<EOF
FoamFile { version 2.0; format ascii; class volVectorField; object U; }
dimensions [0 1 -1 0 0 0 0];
internalField   uniform (0 0 $VA);
boundaryField
{
    inlet   { type fixedValue; value uniform (0 0 $VA_IN); }
    outlet  { type inletOutlet; inletValue uniform (0 0 $VA_IN); value uniform (0 0 $VA_IN); }
    hub     { type noSlip; }
    casing  { type noSlip; }
    rotor   { type noSlip; }
}
EOF
cat > "$CASE/0/p" <<EOF
FoamFile { version 2.0; format ascii; class volScalarField; object p; }
dimensions [0 2 -2 0 0 0 0];
internalField   uniform 0;
boundaryField
{
    inlet   { type zeroGradient; }
    outlet  { type fixedValue; value uniform 0; }
    hub     { type zeroGradient; }
    casing  { type zeroGradient; }
    rotor   { type zeroGradient; }
}
EOF
cat > "$CASE/0/k" <<EOF
FoamFile { version 2.0; format ascii; class volScalarField; object k; }
dimensions [0 2 -2 0 0 0 0];
internalField   uniform 3.0;
boundaryField
{
    inlet   { type fixedValue; value uniform 3.0; }
    outlet  { type inletOutlet; inletValue uniform 3.0; value uniform 3.0; }
    hub     { type kqRWallFunction; value uniform 3.0; }
    casing  { type kqRWallFunction; value uniform 3.0; }
    rotor   { type kqRWallFunction; value uniform 3.0; }
}
EOF
cat > "$CASE/0/omega" <<EOF
FoamFile { version 2.0; format ascii; class volScalarField; object omega; }
dimensions [0 0 -1 0 0 0 0];
internalField   uniform 1500;
boundaryField
{
    inlet   { type fixedValue; value uniform 1500; }
    outlet  { type inletOutlet; inletValue uniform 1500; value uniform 1500; }
    hub     { type omegaWallFunction; value uniform 1500; }
    casing  { type omegaWallFunction; value uniform 1500; }
    rotor   { type omegaWallFunction; value uniform 1500; }
}
EOF
cat > "$CASE/0/nut" <<EOF
FoamFile { version 2.0; format ascii; class volScalarField; object nut; }
dimensions [0 2 -1 0 0 0 0];
internalField   uniform 0;
boundaryField
{
    inlet   { type calculated; value uniform 0; }
    outlet  { type calculated; value uniform 0; }
    hub     { type nutkWallFunction; value uniform 0; }
    casing  { type nutkWallFunction; value uniform 0; }
    rotor   { type nutkWallFunction; value uniform 0; }
}
EOF

cat > "$CASE/constant/transportProperties" <<'EOF'
FoamFile { version 2.0; format ascii; class dictionary; object transportProperties; }
transportModel  Newtonian;
nu              [0 2 -1 0 0 0 0] 1.478e-05;
EOF
cat > "$CASE/constant/turbulenceProperties" <<'EOF'
FoamFile { version 2.0; format ascii; class dictionary; object turbulenceProperties; }
simulationType  RAS;
RAS
{
    RASModel        kOmegaSST;
    turbulence      on;
    printCoeffs     on;
}
EOF
cat > "$CASE/constant/MRFProperties" <<EOF
FoamFile { version 2.0; format ascii; class dictionary; object MRFProperties; }
MRF1
{
    cellZone    rotorZone;
    active      yes;
    origin      (0 0 0);
    axis        (0 0 1);
    omega       $OMEGA;
}
EOF

# surfaceFeatureExtract needs its own dictionary; without it the tool exits 1,
# writes no .eMesh, and snappyHexMesh then dies on the missing features file --
# which reads like a mesh problem but is a missing input.
cat > "$CASE/system/surfaceFeatureExtractDict" <<'EOF'
FoamFile { version 2.0; format ascii; class dictionary; object surfaceFeatureExtractDict; }
rotor.stl
{
    extractionMethod    extractFromSurface;
    includedAngle       150;
    writeObj            yes;
}
EOF

cat > "$CASE/system/fvSchemes" <<'EOF'
FoamFile { version 2.0; format ascii; class dictionary; object fvSchemes; }
ddtSchemes      { default steadyState; }
gradSchemes     { default Gauss linear; }
divSchemes
{
    default         none;
    div(phi,U)      Gauss upwind;
    div(phi,k)      Gauss upwind;
    div(phi,omega)  Gauss upwind;
    div((nuEff*dev2(T(grad(U))))) Gauss linear;
}
laplacianSchemes { default Gauss linear corrected; }
interpolationSchemes { default linear; }
snGradSchemes   { default corrected; }
wallDist        { method meshWave; }
EOF
cat > "$CASE/system/fvSolution" <<'EOF'
FoamFile { version 2.0; format ascii; class dictionary; object fvSolution; }
solvers
{
    p
    {
        solver GAMG;
        smoother DICGaussSeidel;
        tolerance 1e-7;
        relTol 0.05;
    }
    "(U|k|omega)"
    {
        solver smoothSolver;
        smoother symGaussSeidel;
        tolerance 1e-8;
        relTol 0.1;
    }
}
SIMPLE
{
    nNonOrthogonalCorrectors 1;
    consistent      yes;
}
relaxationFactors
{
    fields    { p 0.3; }
    equations { U 0.7; "(k|omega)" 0.7; }
}
EOF

python3 - "$CASE/system/snappyHexMeshDict" "$MAX_CELLS" "$ZMID" <<'PY'
import sys
path, maxcells, zmid = sys.argv[1], sys.argv[2], sys.argv[3]
with open(path, 'w') as fh:
    fh.write("""FoamFile { version 2.0; format ascii; class dictionary; object snappyHexMeshDict; }
castellatedMesh true;
snap            true;
addLayers       false;

geometry
{
    rotor.stl
    {
        type triSurfaceMesh;
        name rotor;
    }
}

castellatedMeshControls
{
    maxLocalCells        %s;
    maxGlobalCells       %s;
    minRefinementCells   10;
    maxLoadUnbalance     0.10;
    nCellsBetweenLevels  2;
    features
    (
        { file "rotor.eMesh"; level 2; }
    );
    refinementSurfaces
    {
        rotor
        {
            level (1 2);
            patchInfo { type wall; }
        }
    }
    resolveFeatureAngle 30;
    refinementRegions {}
    locationInMesh      (0.030 0.0 %s);
    allowFreeStandingZoneFaces true;
}

snapControls
{
    nSmoothPatch    3;
    tolerance       2.0;
    nSolveIter      30;
    nRelaxIter      5;
}

addLayersControls
{
    layers {}
    relativeSizes       true;
    expansionRatio      1.2;
    finalLayerThickness 0.3;
    minThickness        0.1;
    nGrow               0;
    featureAngle        60;
    nRelaxIter          3;
}

meshQualityControls
{
    maxNonOrtho          70;
    maxBoundarySkewness  20;
    maxInternalSkewness   4;
    maxConcave           80;
    minVol               1e-14;
    minTetQuality        1e-15;
    minArea              -1;
    minTwist             0.02;
    minDeterminant       0.001;
    minFaceWeight        0.02;
    minVolRatio          0.01;
    minTriangleTwist     -1;
    nSmoothScale         4;
    errorReduction       0.75;
}

mergeTolerance 1e-6;
""" % (maxcells, maxcells, zmid))
PY

# the rotating cellZone: the axial slab that contains the blade row
cat > "$CASE/system/topoSetDict" <<EOF
FoamFile { version 2.0; format ascii; class dictionary; object topoSetDict; }
actions
(
    {
        name    rotorZone;
        type    cellZoneSet;
        action  new;
        source  cylinderToCell;
        p1      (0 0 $ZR0);
        p2      (0 0 $ZR1);
        radius  $R_CAS;
    }
    {
        name    rotorZone;
        type    cellZoneSet;
        action  subset;
        source  boxToCell;
        box     (-1 -1 $ZR0) (1 1 $ZR1);
    }
);
EOF

cat > "$CASE/system/controlDict" <<EOF
FoamFile { version 2.0; format ascii; class dictionary; object controlDict; }
application     simpleFoam;
startFrom       startTime;
startTime       0;
stopAt          endTime;
endTime         $END_TIME;
deltaT          1;
writeControl    timeStep;
writeInterval   100;
purgeWrite      1;
writeFormat     ascii;
writePrecision  7;
writeCompression off;
timeFormat      general;
timePrecision   6;
runTimeModifiable true;
functions
{
    forcesRotor
    {
        type            forces;
        libs            ("libforces.so");
        writeControl    timeStep;
        writeInterval   1;
        log             yes;
        patches         (rotor);
        rho             rhoInf;
        rhoInf          1.225;
        CofR            (0 0 0);
    }
    inletP
    {
        type            surfaceFieldValue;
        libs            ("libfieldFunctionObjects.so");
        writeControl    timeStep;
        writeInterval   20;
        log             yes;
        writeFields     false;
        regionType      patch;
        name            inlet;
        operation       areaAverage;
        fields          (p);
    }
    outletP
    {
        type            surfaceFieldValue;
        libs            ("libfieldFunctionObjects.so");
        writeControl    timeStep;
        writeInterval   20;
        log             yes;
        writeFields     false;
        regionType      patch;
        name            outlet;
        operation       areaAverage;
        fields          (p);
    }
}
EOF

cd "$CASE" || exit 1

echo "=== blockMesh ==="
timeout 300 blockMesh > log.blockMesh 2>&1
rc=$?
cells=$(grep -o 'nCells: [0-9]*' log.blockMesh | head -1 | awk '{print $2}')
echo "rc=$rc  ${cells:-?} cells"
if [ -z "$cells" ]; then echo "NO BASE MESH"; tail -25 log.blockMesh; exit 7; fi

STAGE="${STAGE:-full}"

echo "=== surfaceFeatureExtract ==="
if [ "$STAGE" = "block" ]; then
  echo "STAGE=block: stopping after blockMesh on purpose"
  exit 0
fi
ulimit -v 1200000
timeout 300 surfaceFeatureExtract > log.feature 2>&1
echo "rc=$? eMesh=$(ls constant/triSurface/*.eMesh 2>/dev/null | wc -l)"

echo "=== snappyHexMesh ==="
ulimit -v 1500000
timeout 1800 snappyHexMesh -overwrite > log.snappy 2>&1
echo "rc=$?"
grep -E "Finished meshing|Cells:|Failed " log.snappy | tail -6

echo "=== topoSet + setsToZones ==="
timeout 300 topoSet > log.topoSet 2>&1
echo "topoSet rc=$?"
timeout 300 setsToZones -noFlipMap > log.setsToZones 2>&1
echo "setsToZones rc=$?"

echo "=== checkMesh ==="
timeout 300 checkMesh > log.checkMesh 2>&1
grep -E "^ *cells:|Failed [0-9]|Mesh OK" log.checkMesh | head -6

# TIP-GAP GATE. The first corrected case had 0.3 mm asked for and -0.01561 mm
# delivered: snappyHexMesh snapped the blade tip through the casing, so the tip
# ground the wall instead of running a clearance. A solved number from a case
# welded at the tip is not a thrust prediction, so the run stops here rather
# than after 900 iterations. This measures the REAL meshed surfaces, not the
# nominal ones.
echo "=== tip gap gate ==="
python3 - "$CASE" <<'PY'
import re, sys
case = sys.argv[1]
b = open(case + "/constant/polyMesh/boundary").read()
pts = open(case + "/constant/polyMesh/points", errors="ignore").read()
P = re.findall(r"\(([-0-9.eE+]+)\s+([-0-9.eE+]+)\s+([-0-9.eE+]+)\)", pts)
P = [(float(a), float(c), float(d)) for a, c, d in P]
faces = open(case + "/constant/polyMesh/faces", errors="ignore").read()
groups = [(m.start(), m.group(2)) for m in re.finditer(r"\n(\d+)\(([^)]*)\)", faces)]
def patch_r(name):
    m = re.search(name + r"\s*\{[^}]*?nFaces\s+(\d+);[^}]*?startFace\s+(\d+);", b, re.S)
    if not m:
        return None
    nf, sf = int(m.group(1)), int(m.group(2))
    rs = []
    for _pos, body in groups[sf:sf + nf]:
        idx = [int(x) for x in body.split()]
        if idx:
            x, y, _z = P[idx[0]]
            rs.append((x * x + y * y) ** 0.5)
    return rs
rr = patch_r("rotor"); rc = patch_r("casing")
if not rr or not rc:
    print("GATE FAIL: could not read both patches"); sys.exit(9)
tip, wall = max(rr), min(rc)
gap = wall - tip
print("meshed rotor tip r %.5f  casing r %.5f  gap %.5f m (%.3f mm)" % (tip, wall, gap, gap * 1000))
print("as a fraction of the 0.0219 m tip chord: %.2f %%" % (100 * gap / 0.0219))
if gap <= 0.0002:
    print("GATE FAIL: tip gap %.5f m is closed or unresolveable; the blade is welded" % gap)
    print("REFUSING to solve: a welded tip is a contact model, not a ducted fan.")
    sys.exit(9)
print("GATE PASS: tip gap is open")
PY
GAP_RC=$?
if [ $GAP_RC -ne 0 ]; then echo "stopping: tip gap gate failed (rc=$GAP_RC)"; exit 9; fi
echo "=== patches ==="
python3 - "$CASE/constant/polyMesh/boundary" <<'PY'
import re, sys
txt = open(sys.argv[1]).read()
names = re.findall(r'^\s{4}(\w+)\s*$', txt, re.M)
names += re.findall(r'^\s{4}(\w+)\s*\n\s*\{', txt, re.M)
print("patches:", sorted(set(names)))
PY

echo "=== simpleFoam ==="
ulimit -v 1800000
timeout 5400 simpleFoam > log.simpleFoam 2>&1
echo "rc=$?"

echo "=== last iterations ==="
grep -E "^Time = " log.simpleFoam | tail -3
grep -E "Solving for U[xyz]" log.simpleFoam | tail -3

echo "=== forces summary (last) ==="
python3 - "$CASE/log.simpleFoam" <<'PY'
import re, sys
txt = open(sys.argv[1], errors='ignore').read()
blocks = re.findall(
    r'forces forcesRotor (?:write|output):\s*\n\s*sum of forces:\s*\n'
    r'\s*Total\s*:\s*\(([^)]+)\)', txt)
if not blocks:
    print("no force blocks found")
else:
    first = [float(x) for x in blocks[0].split()]
    last = [float(x) for x in blocks[-1].split()]
    print("blocks %d" % len(blocks))
    print("first force (N): %.6g %.6g %.6g" % tuple(first))
    print("last  force (N): %.6g %.6g %.6g" % tuple(last))
PY

echo "=== pressure rise ==="
grep -E "areaAverage\(p\)" log.simpleFoam | tail -4
echo "=== DONE ==="