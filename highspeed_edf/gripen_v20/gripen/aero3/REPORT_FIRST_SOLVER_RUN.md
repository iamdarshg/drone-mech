# Solver runs on the Gripen aero mesh — the "laminar A/B" was confounded, retracted

Status: **the case runs and diverges. The cause is NOT established, and the
conclusion this file carried earlier today — "the divergence is the mesh, not the
setup" — is withdrawn.** It rested on an A/B whose two arms shared a broken
starting field, which I measured after writing the conclusion.

This is the second retraction in this investigation, and both were caught the same
way: by measuring something I had assumed. The first was `potentialFoam` (thought
to be failing for an unknown reason; it was a missing `Phi` solver entry of
mine). This one is worse, because it produced a confident wrong answer rather
than an incomplete one.

## What the runs did

Case `/root/aero/gripen_case`, WSL `Ubuntu2404`, 307,169 tets, kOmegaSST +
wall functions on a retyped `aircraft` wall, `simpleFoam` single rank, freestream
83.9 m/s, ρ 1.225, ν 1.5e-5.

| run | starting field | steps reached | first \|F\| report | peak \|F\| |
|---|---|---|---|---|
| 1 | `uniform (83.9 0 0)` | 22 | **565.07 N** | 9.64e20 |
| 2 | `uniform (83.9 0 0)`, relaxed, upwind | 120 | **4736.21 N** | 2.05e53 |
| 3 | `potentialFoam` field | 300 | **7.68e8 N** | 7.66e132 |
| laminar A/B | `potentialFoam` field | 80 | **7.68e8 N** | 5.53e39 |

All four exited **0**. All four diverged.

## Why the A/B is worthless

The first force report splits by *starting field*, not by turbulence model: runs 3
and the laminar arm both begin at **7.68e8 N and agree to eight significant
figures**. Two independent physical divergences do not do that. One shared bad
starting field does.

So I measured the field instead of arguing about it (`u-field-audit.py` over the
`0/U` that `potentialFoam` wrote):

    cells                      : 307169
    |U| min                    : 2.917964e-06 m/s
    |U| p01                    : 7.917541e-02
    |U| median                 : 1.550085e+00 m/s
    |U| p99                    : 1.302788e+01
    |U| max                    : 2.981794e+07 m/s
    cells < 1 m/s              : 72218  (23.5 %)
    cells within 10% of 83.9   : 25     (0.0 %)

**The field is not the freestream.** Not one part in ten thousand of the domain
carries 83.9 m/s; the median cell carries 1.55 m/s; 23.5 % are below 1 m/s; and it
contains a 2.98e7 m/s cell, which is not a velocity at all. It also fails to be
solenoidal in any useful sense despite `potentialFoam` reporting continuity error
5.7e-07 — those are different statements, and I conflated them.

So runs 3 and the laminar arm were, in effect, started from a corrupted velocity
field. **They say nothing about the turbulence model and nothing about the mesh.**
The conclusion "turbulence is ruled out as the cause" that this file previously
stated in bold is withdrawn.

The one thing they do establish is narrower and still worth having: this mesh and
case *amplify* arbitrary bad initial data into a total blow-up within 2–5 steps,
which is a real statement about conditioning. It is not a statement about which
model is wrong.

## What is actually established

Things measured, not argued:

- **The toolchain works.** `gmshToFoam` converts cleanly (307,169 tets, both
  patches, no `defaultFaces`), the dictionaries parse, all five turbulence fields
  construct, `simpleFoam` and `potentialFoam` both run and write fields.
- **The mesh is watertight but poor.** `checkMesh -allGeometry -allTopology`
  passes boundary openness (5.2292805e-19), cell volumes (7.9137149e-15 to
  0.013475576, total 187.92394 m³), face pyramids, face tets, angles, flatness and
  concave cells; it fails 5 quality checks: 109,455 cells (35.6 %) with
  determinant < 0.001, 26,574 faces with interpolation weight < 0.05, 205 faces
  with volume ratio < 0.01, average non-orthogonality 40.547° (25,833 faces over
  70°, 283 skew at max 6.611), and 2 cells at aspect 4464.2.
- **The aircraft surface is closed and consistently wound.** All 195,490
  triangles read back: 293,235 unique edges, **0 seen once**, **0 non-manifold**,
  signed volume **+0.029936 m³** against an expected +0.028579 (ratio +1.0475),
  0 triangles below 1e-12 m².
- **The freestream is aligned with the fuselage.** The aircraft group spans
  x −0.802..0.798 (**1600.00 mm** = the 1596.19 mm length), y 396.00 mm, z
  852.00 mm (the 849.95 mm span). So `(83.9 0 0)` is nose-to-tail, not broadside.

## The open question, stated honestly

Three candidate causes, none eliminated:

1. **The starting field.** `potentialFoam` produced something that is not a
   freestream and is not physically meaningful (max 2.98e7 m/s). Its convergence
   report was taken as success and was not sufficient evidence.
2. **The mesh.** 35.6 % near-degenerate cells and 26,574 one-sided interpolation
   faces is not a marginal mesh, and the amplification of bad data in 2–5 steps is
   consistent with it.
3. **The boundary conditions.** `inletOutlet` on all six faces of a box whose
   outflow face is not known a priori, plus `freestreamPressure` from a potential
   that was itself broken, is not obviously right.

Ranking them without a measurement would be guessing, which is what produced the
retraction. The measurement that discriminates is cheap and specified:

**Empty-box test.** Same BCs, no aircraft surface. If an empty box diverges, the
BC set or the solver configuration is wrong and neither the surface mesh nor the
turbulence model is implicated. If the empty box converges, the surface is.

**Fix the start first, though.** A run whose initial field has a 2.98e7 m/s cell
is not a test of anything. Before the empty-box test, `potentialFoam` must be
verified to return a field near 83.9 m/s with small perturbations, or the case
should simply start from `uniform (83.9 0 0)` — which is, after all, what runs 1
and 2 did, and their first force report (565 N and 4736 N) is at least the right
order for a 1.6 m airframe.

## Traps recorded, all of which cost me a wrong conclusion

**`checkMesh` exits 0 while printing `Failed 5 mesh checks`** — verified twice.
**`simpleFoam` exits 0 while diverging** — all four runs. Reaching `endTime` is
not convergence and the exit code says nothing. `solver-gate.py` now reads the
force history instead and refuses to call a run converged unless the forces are
finite, physically sane (|F| < 1e6 N for a 2 kg aircraft) and settled within 2 %
between the last two reports.

**Comparing `checkMesh` runs with different flags manufactures an improvement.**
After retyping `aircraft` from `patch` to `wall`, plain `checkMesh` reported 2
failures against an earlier 5. It was purely `-allGeometry -allTopology` switching
on the determinant, interpolation-weight and volume-ratio checks: side by side
with identical flags, **2 default / 5 full, before and after, identical failures
both times.** The retype fixed nothing about convergence — it was necessary, not
sufficient.

**`gmshToFoam` makes every 2-D physical group type `patch`.** A no-slip wall must
be `wall` or the wall functions abort at construction. That is a property of the
case, not the mesh.

**A repairable collapse needs the sign.** `repair-analysis.py` first reported
that no node move could repair the collapsed cell, because it took `abs()` of the
apex's signed distance and so pushed the apex *through* the face it was retreating
from, inverting the cell it meant to fix. Kept signed, a 2.30 µm move gives aspect
1e-3 at +2.050e-12 m³ minimum neighbour volume. Second dropped-sign error in this
programme.

## Provenance

Native runs on this host, 2026-12-04. No number here is extrapolated.

Logs live in `/root/aero/gripen_case` (`log.checkMesh`, `log.gmshToFoam`,
`log.potentialFoam`, `log.potentialFoam2`, `log.simpleFoam`, `log.simpleFoam2`,
`log.simpleFoam3`, `log.laminar`) and copies used for the gate tests are in
`C:\kictmp\oflogs`.

Every run was bounded before launch: `ulimit -v` ~0.9–1.1 GB, a `timeout` wall
cap, a free-RAM floor checked immediately beforehand, and a step cap. The WSL
distro is capped at 2,345 MB and a neighbouring session's `simpleFoam` was live in
`/root/aero/of3`, so the floor was also protecting someone else's run. The machine
owner interrupted this work once ("Sorry I killed wsl I had to work on
something"); all numbers were re-read from surviving logs afterwards.

The empty-box test and the `potentialFoam` fix have **not** been run: the memory
gate (`D:\CodeProjects\dsh-resource-guard\gate.ps1`) was in its critical tier
(0.57–1.56 GiB free, zero new jobs permitted) for the remainder of the session.
