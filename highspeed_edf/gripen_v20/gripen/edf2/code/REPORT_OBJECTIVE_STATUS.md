# Objective status: airframe + power unit + coupled aeroelastic/thermal + CAM + moulds

**Basis of this document.** Every figure was read back out of the artefact file that
would have to exist for the claim to be true, and every claim is re-derivable by
running `code/verify_objective.py`. Nothing here rests on a previous HANDOFF note or
on an earlier turn's narration: this project has a recorded history of documents
that drifted from their data (a stale tip line, a capacitor headline three rounds
out of date, a "0.0 mm drill" that was really a DRC floor), so the gate reads data.

The gate is load-bearing, not decorative: `code/mutate_objective_gate.py` breaks one
real input per clause and requires the gate to fail. **9 of 9 mutations are caught
and the untouched baseline is green.** A 69-check gate that had never been shown to
fail would belong to the same family as the skill-refs checker that once answered
GREEN on every mutation.

---

## The objective, clause by clause

### 1. The whole airframe — ARTFACT PRESENT, WITH A STATED SCOPE

`code/airframe_coupling.py` is the integrator; `airframe_coupling_auw.json` is its
output. It carries the airframe's reference stations (CG at 0.1606 m, duct at
0.33 m, tail at 0.56 m), 6 load cases and a 480 km/h / 6-motor design point.

**Three lifting surfaces are carried as structures: wing, canard, fin.** The
fuselage is a mass and a moment arm — *not* a flexible body. That is stated in the
model's own docstring (lines 28–32: "no wing-body-canard-fuselage interaction, no
fuselage flexibility … therefore cannot produce a body-freedom flutter mode") and
the gate now checks that the limitation is declared rather than leaving a reader to
discover it. So "the whole airframe" is honest for loads, trim, thrust and thermal
state, and explicitly short of a flexible fuselage.

### 2. Power unit via pyCycle — PRESENT AND SOLVED

`code/pycycle_edf.py` imports pyCycle and builds a three-stage fan, inlet and nozzle.
The result (`pycycle_edf.json`) carries real numbers, not placeholder rows:

| quantity | value |
|---|---|
| gross thrust | 97.98 N |
| mass flow | 0.8106 kg/s |
| stations | 6 |
| stage pressure rise | 3,193 Pa then 3,259 Pa (monotone) |
| stage shaft power | −2,207 / −2,164 / −2,208 W (work into the flow) |

Convergence is not taken from a file's existence — OpenMDAO writes a report
directory whether or not it converged. **The evidence the solve closed is physical:
total pressure rises monotonically across all three fan stages and the shaft power
carries the sign that means work is being done on the flow.** A diverged fan does
not produce that.

### 3. Coupled aeroelastic + thermal — PRESENT, AND PROVEN NON-DECORATIVE

This was the clause worth being suspicious about. The coupled output carries
`thermal_temp_c` on every cruise row, which *looks* like coupling — but a constant
can ride along in a JSON doing nothing at all, and reading
`airframe_coupling.py:516-518` shows the structure temperature is computed **once**
at the design point and passed unchanged to every speed. Measured consequence: the
thermal column reads 26.657 °C on all four cruise speeds (spread 0.0000 °C).

So the coupling was tested the only way that cannot lie — perturb the temperature
and see whether the structure moves (`code/prove_coupling.py`):

| structure temp | E | tip deflection | tip twist | **flutter speed** |
|---|---|---|---|---|
| 25 °C | 3.500 GPa | 0.1588 mm | −0.0273° | **192.64 m/s** |
| 40 °C | 2.825 GPa | 0.1967 mm | −0.0338° | **173.07 m/s** |
| 55 °C | 2.150 GPa | 0.2585 mm | −0.0445° | **150.98 m/s** |

Over 25 → 55 °C: **flutter speed falls 21.6 %** and **tip deflection rises 62.8 %**,
with the modulus losing 38.6 %. Both changes are in the physically correct direction
(hotter → softer → more deflection, lower flutter). The coupling is load-bearing.

**The honest limit:** this is a one-directional coupling at a single thermal state,
not a per-point thermal solve. Temperature does not vary with flight speed in this
model, and the JSON shows that because it never varies. Saying "coupled" without
that qualifier would overstate it.

### 3b. What the coupled solve actually says about the aircraft

Simulating the whole airframe is only worth doing if it answers a question, so here
is what the trim balance returns at the four cruise points:

| speed | drag | thrust available | **margin** |
|---|---|---|---|
| 200 km/h | 15.60 N | 131.41 N | +115.80 N |
| 300 km/h | 31.71 N | 108.64 N | +76.93 N |
| 400 km/h | 55.35 N | 90.15 N | +34.80 N |
| **480 km/h** | **79.35 N** | **77.20 N** | **−2.16 N** |

**The 480 km/h design point is not achievable: the aircraft is short 2.16 N of
thrust.** The margin crosses zero between 400 and 480 km/h. This is not a new
discovery — the programme already records a ~302 km/h ceiling and a 480 km/h gap —
but it is now visible in the coupled solve rather than in a separate note, and it is
the same conclusion reached from the propulsion side (79.10 N needed, the duct
delivers 77.20 N).

Flutter is *not* the binding limit at the design point: Vf = 190.58 m/s against
133.33 m/s design speed, a **+42.9 % margin (Vf/V = 1.429)**. The structure is
adequate; the propulsion is not.

### 4. CAM output for each blade — PRESENT

Two programs per stage, six in total, all real G-code with rapids, feed moves and a
spindle command:

| stage | programs | lines each | cutting moves | tool |
|---|---|---|---|---|
| 1 | stage1_A.nc, stage1_B.nc | 9,036 | 17,148 | 6.0 mm ball, 0.3 mm stepover |
| 2 | stage2_A.nc, stage2_B.nc | 7,653 | 14,406 | 6.0 mm ball |
| 3 | stage3_A.nc, stage3_B.nc | 7,000 | 13,100 | 6.0 mm ball |

**What "for each blade" means here, stated precisely.** A and B are the two machining
*setups* of the same blade (`setup: +normal` and `setup: -normal`), not two different
blades — a three-axis machine cannot reach the underside without turning the part
over, so each blade needs both programs. The rotors carry **8, 7 and 6 blades per
stage** (`STAGE_BLADES` B values), and every blade within a stage is geometrically
identical (same section schedule, same CFD-derived incidence). So there is one CAM
program *per blade type*, and that program machines all 8 / 7 / 6 copies. If the
goal meant "one file for every individual blade", that would be 21 copies of three
programs and would machine nothing different — I am reading it as per blade type and
saying so rather than silently claiming 21 outputs.

Each stage records its own stock billet (e.g. stage 1: 22.60 × 33.65 × 8.41 mm) and
a per-blade machining frame. Two setups per blade (A/B), three-axis drop-cutter
raster finishing — the receipt states that a full five-axis path was not attempted.

### 5. 3D files for the CFRP moulds — PRESENT

Lower and upper mould halves for all three stages, each as **both STL and STEP**,
and a cavity model per stage. Volumes are positive solids, not shells:

| stage | lower | upper | cavity |
|---|---|---|---|
| 1 | 4,416 tris / 11,019 mm³ | 11,134 tris / 25,376 mm³ | 33,542 tris / 801 mm³ |
| 2 | 2,146 tris / 9,640 mm³ | 8,190 tris / 21,949 mm³ | 16,398 tris / 557 mm³ |
| 3 | 1,518 tris / 8,806 mm³ | 7,110 tris / 19,958 mm³ | 13,016 tris / 393 mm³ |

Mould parameters are recorded: 0.05 mm clearance, 8.0 mm base, 6.0 mm margin,
4.0 mm dowels, 0.6 mm radial extension. A shell (volume ≈ 0) and an inverted mesh
(negative volume) both still load as files, so the gate checks signed volume.

---

## What this document does NOT claim

* **Not a flexible-fuselage model.** Wing, canard and fin are beams; the fuselage is
  mass and arm. A body-freedom flutter mode is outside this model.
* **Not 3-D CFD.** Aerodynamic loads are strip/VLM. The OpenFOAM case in this tree
  still diverges (the empty-box control converged, which locates the fault in the
  mesh), so there is no converged CFD force field to load from.
* **Not a per-point thermal solve.** Temperature is one value from the design point.
* **The thermal resistances are assumed.** The ordering of which node binds first is
  the result; the absolute burst times are bounds.
* **CAM files are valid G-code, not proven-correct toolpaths.** A program can move
  correctly and still cut the wrong shape. Nobody has cut these.
* **Mould solids are closed and positive-volume, not dimensionally inspected**. The
  cavity volumes (801/557/393 mm³) have not been compared against the blade solids
  as a shrink/clearance check.
* **Nothing has been manufactured, printed, cut or spun.**

## Gate

`code/verify_objective.py` — 69 checks, 0 fail, exit 0.
`code/mutate_objective_gate.py` — 9 mutations, 0 missed, proving the gate fails when
any clause's evidence is removed or falsified.