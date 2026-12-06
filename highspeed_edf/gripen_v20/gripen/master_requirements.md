# MASTER REQUIREMENTS — locked

**Status: LOCKED.** These are the owner's requirements for the Gripen EDF
aircraft. Nothing else belongs in this file.

This file states **what the aircraft must do**. It does **not** state how —
no duct diameters, no chosen body length, no rotor size, no servo part, no
battery chemistry. Those are design decisions and they live in `MASTER.md` and
the design documents, where they can change without touching this file.

If a number in `MASTER.md` cannot satisfy a requirement here, the requirement
wins and the gap is recorded against it.

---

## 0. The lock

This file is enforced by `tools/requirements-lock/`:

- `watch.ps1` runs every 60 s. It compares this file against the committed
  version in git. **Any change that was not accepted is reverted, silently and
  immediately, whoever made it.**
- `accept.ps1` is the only way to change it. It must be run by the owner in a
  new PowerShell window; it shows the diff and requires a typed confirmation,
  then commits. Only then does the watchdog see a matching file.

A requirement that exists only as prose is not a requirement. Every row below
carries a **Verify** (how we would prove it) and a **Gap** (how far current
design work is from it). A requirement is never deleted because today's design
misses it — the gap is recorded and the requirement stands.

## These are floors, not targets

**Every performance, rate and thrust requirement in this file is a lower
bound.** Exceeding it is success, and the further above it the design goes, the
better the design is. Nobody optimises *to* these numbers — they are the
minimum a compliant aircraft must clear, and every one of them is worth beating
by as much as the design can manage.

Some requirements are **ceilings** instead, and the asymmetry is deliberate:

- **R-01 and R-02** (body length, wingspan) are **hard maximums**. Smaller is
  fine; larger is non-compliant. There is no credit for being under them, only
  the absence of a violation.
- **R-12 and R-13** (50 A nominal, 60 A burst) are **maximums per stage**, not
  operating points to sit at. Running a stage *below* 50 A is normal and good;
  the numbers exist so nothing is designed that needs more. A stage that only
  works at 55 A is non-compliant, however much thrust it makes.
- **R-09 to R-11 and R-14** (two ducts, three stages each, 12S, six stages)
  describe **the architecture the owner has specified**. They are defined
  values, not scores. A seventh stage is not "better" than six; it is a
  different aircraft the owner did not ask for.

Everything else — speed, thrust-to-weight, turn rate, climb rate, endurance,
safety factors, margins — is a floor to clear and then keep climbing.

---

## 1. Airframe envelope

| ID | requirement | value | verify | gap |
|---|---|---|---|---|
| R-01 | maximum body length | **≤ 1.35 m** | measure the outer solid, nose to tail | not yet checked against the current solid |
| R-02 | maximum wingspan | **≤ 1.00 m** | measure the outer solid, tip to tip | not yet checked against the current solid |

R-01 and R-02 are **hard limits**, not targets. A design that exceeds either is
non-compliant however well it flies.

---

## 2. Performance

| ID | requirement | value | verify | gap |
|---|---|---|---|---|
| R-03 | top speed | **≥ 480 km/h** | level flight, thrust = drag | shortfall recorded in `MASTER.md` §2.2 (22.10 N made vs 79.10 N drag at 480 km/h) |
| R-04 | thrust-to-weight, 0–100 km/h | **T/W ≥ 2.0** | total installed thrust ÷ weight across the band | not yet met at current sizing |
| R-05 | thrust-to-weight, 0–200 km/h | **T/W ≥ 1.0** | same, across the band | not yet met at current sizing |
| R-06 | turn rate | **≥ 45 °/s** sustained | rate of heading change in a level or climbing turn | not yet computed |
| R-07 | climb rate | **≥ 15 body lengths per second** | vertical speed ÷ body length | not yet computed; at the 1.35 m limit this is 20.25 m/s |
| R-08 | manoeuvrability | **high** | R-06, R-07 and control authority together | R-06 and R-07 are the measurable form of this |

R-04 and R-05 are a **band requirement**: T/W ≥ 2.0 through 0–100 km/h, and
T/W ≥ 1.0 through 0–200 km/h. The band matters as much as the number — a design
that meets 2.0 at rest and falls below 1.0 at 150 km/h fails R-05.

R-07 is stated in **body lengths per second**, not m/s, so it scales with the
airframe the owner chooses. Do not convert it into a fixed m/s figure in this
file.

---

## 3. Propulsion

| ID | requirement | value | verify | gap |
|---|---|---|---|---|
| R-09 | duct count | **2 ducts** | design layout; two separate flow paths | not yet built |
| R-10 | staging per duct | **3 stages (tri-stage)** | three rotor rows per duct, in series | not yet built |
| R-11 | cell count per stage | **12S** on every stage | electrical schematic; two 6S packs in series per stage | 12S packs are not purchasable, so each stage is a series pair |
| R-12 | nominal current per stage | **≤ 50 A** | bench measurement at the nominal operating point | solved single-stage current is 17.20 A, so nominal has headroom |
| R-13 | burst current per stage | **≤ 60 A** | bench measurement, burst duration recorded with it | not yet measured |
| R-14 | stage count total | **6 stages** (2 ducts × 3) | R-09 × R-10 | — |

**R-14 consequence, so it cannot be misquoted.** Six stages at the 50 A ceiling
on 12S is **15 000 W** electrical; at the 60 A burst ceiling it is **18 000 W**.
Those are the **maximum** the pack, the ESCs and the thermal network must be
able to survive — not the power the aircraft is expected to draw. The solved
single-stage operating point is 17.20 A, so the aircraft currently sits at
**4 583 W**, about a third of the ceiling, and that headroom is the point of
having a ceiling.

---

## 4. Installed hardware

| ID | requirement | value | verify | gap |
|---|---|---|---|---|
| R-15 | controller fit | the **drone-arm** controller must fit inside the airframe | solid clearance check against the airframe at the mounting station | selection may change; the fit must hold for whatever is current |
| R-16 | ESC fit | the **drone-arm** ESC must fit inside the airframe, for all six stages | same clearance check; count and mounting included | same |
| R-17 | motor fit | the **drone-arm** motor choice must fit each duct stage | same clearance check at the fan station | same |

R-15…R-17 are **fit** requirements, not selection requirements. The owner may
change which controller, ESC or motor is used at any time; what must remain true
is that whatever is current **fits**. A selection that does not fit is a design
error even if it is the best part.

---

## 5. Deliverables

| ID | requirement | value | verify | gap |
|---|---|---|---|---|
| R-18 | CAM output | **one CAM program per blade** | a toolpath file per blade, with cutter, stepover, feed and stock stated | **does not exist** |
| R-19 | mould geometry | **3-D file for the structural carbon-fibre moulds** | a 3-D solid per mould, with split lines and registration | **does not exist** |

---

## 6. Simulation scope

| ID | requirement | value | verify | gap |
|---|---|---|---|---|
| R-20 | whole-airframe simulation | the **whole airframe with the power unit** | one coupled run covering airframe + propulsion | **no whole-airframe result exists** |
| R-21 | aeroelastic coupling | **coupled aeroelastic** simulation | structural response driven by the aero loads | no airframe-level coupled run |
| R-22 | thermal coupling | **coupled thermal** simulation | motor / ESC / pack thermal network driven by the electrical duty | only a single lumped estimate exists |
| R-23 | EDF cycle tool | **pyCycle** for EDF cycle work | the cycle deck imports and runs pyCycle | deck exists; its fan map is a surrogate |

---

## 7. Design guidance from the owner — not requirements

These are the owner's engineering judgements, offered as direction rather than
as numbered requirements. They belong in the design record, not the compliance
record, because they are choices that can be revisited with evidence.

1. **Keep the exhaust near 90 mm or below.** A larger exhaust area drops exit
   velocity, and exit velocity is what sets top speed. Do not buy thrust at low
   speed by enlarging the exit — R-03 is the requirement that pays for it.
2. **Keep the moving inlet duct.** The variable inlet is retained as a design
   feature, not an optional extra.
3. **Keep the architecture's parts interchangeable.** The controller, ESC and
   motor choice come from `drone-arm` and may change; R-15…R-17 exist so that
   whatever is current still fits.

---

## 8. Open questions — decisions the owner has not made

Recorded so that nobody silently decides them. These are **not** requirements.

1. **Duct fit.** The current built rotor and the current shipped duct do not
   share a diameter. This must be settled before duct geometry is drawn.
2. **Pack mass and chemistry.** Several incompatible figures exist. It changes
   stall speed, mass and the hinge-moment case.
3. **Servo selection.** The owner has said the servo numbers in use were not
   sourced properly. Real parts with real sources are needed before the control
   surfaces can be mass-closed.
4. **The 480 km/h lever.** More stages, larger annulus, better stage efficiency,
   or a lower-drag airframe — all measured, none chosen by the owner.
5. **Burst duration.** R-13 caps 60 A but does not say for how long. The burst
   time is what the thermal network is sized against.

---

## 9. Process rules — how numbers enter the record

Not airframe requirements; the rules that keep the record honest.

- Every number in `MASTER.md` carries a provenance tag: `MEASURED`, `NATIVE`,
  `ANALYTICAL`, `OPEN TO CHANGE`, or `SURROGATE`. An untagged number is a defect.
- A number is quoted only at the operating point it was computed at. A bench
  figure may not be relabelled as a flight figure.
- No solver output is quoted unless it traces to a file in this repository.
- A report's numbers are quoted only after its verifier passes.

---

## 10. Change log

| date | change | by |
|---|---|---|
| 2026-12-06 | created and locked; owner's requirements only, with all engineering choices removed | owner-directed |

---

*Locked. `watch.ps1` reverts any unaccepted change to this file. To change a
requirement, run `tools/requirements-lock/accept.ps1` in a new PowerShell
window.*
