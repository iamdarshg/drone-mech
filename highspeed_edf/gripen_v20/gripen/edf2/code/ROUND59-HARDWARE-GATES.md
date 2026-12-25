# Round 59 — Hardware gates at the 2.7 kW design point: ESC, fan, thermal

**Question this round answers.** The owner moved the design point to **2.7 kW electrical per
motor** and asked for a check against the *latest* ESC and fan numbers, not stale ones.
Three gates, each pinned to the file that owns it:

1. **ESC** — what is the authoritative per-phase current rating, and how far is 2.7 kW over it?
2. **Fan** — which of 87.6 / 130.59 / 131.91 / 91.41 mm are hardware and which are targets?
3. **Thermal** — which node binds at 2.7 kW, and what resistance threshold does that set?

Artifacts: `round59_hardware_gates.py` → `round59_hardware_gates.json` (this directory).
Every input file is hashed into `provenance`; the script is read-only on everything else.

**Headline:** 2.7 kW is **not impossible**, but it is **not met** by the hardware as it
stands. It exceeds the 60 A/phase design/burst rating, it needs a fan that does not fit the
measured cavity, and both the ESC and the winding fail the thermal limits at that power.

---

## 1. ESC — 60 A per phase is a design/burst rating, and 2.7 kW exceeds it

**Authoritative rating: 60 A per phase, design/burst** (the current the board was designed
and re-gated to carry, and the number the repo compares against). Owning files:

| what | value | file |
|---|---|---|
| design point / burst rating | **60 A per phase** | `esc-current-place/REPORT.md:25,240-244`; `esc-motor-demand/REPORT.md` §6 |
| ratio to board-only FET continuous limit | **1.67×** | `esc-current-place/REPORT.md:25` |
| board-only continuous, 45 °C ambient, Tj 175 °C | **26.8 – 52.0 A, central 35.9 A** | `esc-current-place/REPORT.md` §3; `04_current.json` |
| with TOLT spreader, case 95 °C | junction bound >300 A (spreader becomes the limit) | `04_current.json`, `REPORT.md:134-139` |
| copper re-measure, newest board (2026-12-25) | 18/18 phases **MET**, worst phase **65.1 A at 18 µm plating**, 44–65 joining vias | `drone-arm/.../rev_b/manufacturing/DEFECTS.md` |
| that same board's other gates | 499 unconnected; 17 clearance pairs <0.6 mm; **15 A BEC FAIL** | `DEFECTS.md` |
| aggregate ceiling, still air | no six-motor board reaches 400–450 A; 0.20 m² finned sink + forced air h≥40 passes | `drone-arm/docs/hardware/ESC_CURRENT_CEILING.md` |

So "60 A" is a **copper/pour and design-burst rating**, not a certified continuous rating.
The copper can already carry 65.1 A worst-phase; the silicon cannot do it continuously
without the top-side spreader the architecture doc mandates.

### Current at 2700 W

2700 W / 44.4 V = **60.81 A per motor at the bus**. The 60 A rating is quoted at the
**phase** node, and the repo's own convention is `I_phase = I_dc / 0.92`
(`esc-motor-demand/derive.py`, `phase_from_bus(convention="repo")`):

| node / condition | current | vs 60 A |
|---|---|---|
| bus, nominal 44.4 V | 60.81 A | +0.81 A |
| **phase, nominal (÷0.92)** | **66.10 A** | **+6.10 A (+10.2 %)** |
| bus, pack sag 8.1 Ah (V_term 43.76 V, 370.17 A pack) | 61.69 A | +1.69 A |
| **phase, pack sag (÷0.92)** | **67.06 A** | **+7.06 A (+11.8 %)** |
| phase at 9.16 Ah (the 45 °C pack fix) | 66.04 A | +6.04 A |

The 8.1 Ah pack at 2.7 kW runs at **45.7 C** (over the 45 C continuous limit) and sags to
43.76 V; upsizing to ~9.16 Ah fixes the C-rate (39.8 C) and cuts the phase current only to
66.04 A — **it does not fix the ESC**.

### Required change

**70 A continuous per phase** covers the 67.06 A sag worst case with 4.3 % margin.
That is **420 A channel-sum (6 × 70 A)** — not the same number as the 400–450 A
`sqrt(3)·6·I_phase` band in `ESC_CURRENT_CEILING.md`, which at 43.3 A/phase is *below*
the 60 A design point. Mixing those two conventions is what made that doc read
"11–25 % above the 360 A spec"; the rating conclusion here does not depend on it.

**Verdict:** 2.7 kW **cannot** be certified on the current 60 A/phase board; it needs a
70 A continuous per-phase ESC (with spreader/real heatsink). The copper alone is short by
1.0 A nominal / 2.0 A at sag before any thermal derating.

---

## 2. Fan — one measured rotor, one measured cavity, two unbuilt design targets

| diameter | what it is | source |
|---|---|---|
| **87.6 mm** | **MEASURED HARDWARE** — the shipped cycle rotor | `geometry/stage1_blade.stl` r 11.5–43.8 mm (round 49); `stage1_rotor.stl` 87.6 × 87.6 mm; `pycycle_edf.py:66` |
| **91.41 mm** | **MEASURED AIRFRAME LIMIT** — inscribed circle of the exhaust cavity | `diameter_audit.json`; `edf_common.py:23-24` (`DUCT_EXIT_W = 0.858·S`, `DUCT_EXIT_H = 0.807·S`, S = 0.113277) → 97.19 × 91.41 mm |
| **130.59 mm** | **DESIGN TARGET (scaffold)** — duct throat at the momentum-floor area | `duct_design.json`; `build_duct_design.py`; stored `fits_airframe = True` is contradicted |
| **131.91 mm** | **DESIGN TARGET (not built)** — redesigned fan, swept-area solve with 0.66 mm tip gap | `duct_geometry.json`; `build_fan_duct_solid.py` (watertight mesh, all gates pass) |

### Fit against the measured hardware

- **87.6 mm fits** the 91.41 mm cavity with **3.81 mm** to spare — that is the only
  circular fan the airframe can currently take.
- **130.59 mm throat and 131.91 mm fan do not fit** the 91.41 mm cavity (by 39.2 and
  40.5 mm).
- **The shipped ducts are flattened, not circular.** `MASTER.md:48-50` gives model duct
  width (shipped, unexpanded) 40.6 mm, (expanded) **84.9 mm**, duct height **95.9 mm**.
  So two shipped ducts total **169.8 mm** and fit the 172 mm fuselage with **2.2 mm** to
  spare. It is two *circular* 87.6 mm fans that would total 175.2 mm (3.2 mm over).
  *Caveat:* the 84.9 × 95.9 mm section is the scale model's duct from MASTER.md, while
  the 97.19 × 91.41 mm cavity is the separate `duct_probe` measurement; the two were
  taken in different rounds and are not fully reconciled (the cavity is 12.3 mm wider
  and 4.5 mm shorter). Both are flattened/oval, so the "two circular fans don't fit"
  arithmetic holds either way.
  Carrying the 0.025726 m² total disk area in flattened ducts of the shipped 95.9 mm
  height would need **170.8 mm per duct (341.6 mm for a pair, 169.6 mm over 172)**; at
  the full 139 mm fuselage height each duct still needs **117.8 mm (235.7 mm for a pair,
  63.7 mm over 172)**. Two circular 131 mm ducts would need 262–264 mm (+90 mm).
- A single 131.91 mm duct fits the 139 mm height in isolation, but not the measured
  cavity and not the two-duct topology the aircraft requires.
- The 131.91 mm rotor's mesh is watertight (0 open edges, positive volume) but the
  duct-internal CFD / loaded efficiency was **never run** (`DESIGN-CHANGE.md`); it is a
  valid CAD part, not a validated propulsor.

**Verdict:** the 2.7 kW design's 131.91 mm fan is a **design target that requires a new
airframe** (wider/taller fuselage + new intake/exhaust cut, in either circular or
flattened section). Today's measurable hardware is the 87.6 mm rotor in the 91.41 mm
cavity.

---

## 3. Thermal — both ESC and winding fail at 2.7 kW; the ESC binds first

Reproduced with `thermal_solver.py` at 2700 W/motor (same pinned terminal values as the
round-58 what-if, so the numbers are comparable). Loss per motor **395.28 W**
(2700 × 0.1464): q_cu 81.1, q_iron 242.9, q_esc 71.3, q_pack 2380.9 W.

| case | ESC °C | winding °C | stator °C | worst node | pass |
|---|---|---|---|---|---|
| **baseline (r_esc 1.70, r_sa 0.3152)** | **157.2** (limit 100) | **181.6** (limit 155) | 137.0 (limit 120) | ESC 1.57× | **FAIL** |
| ESC cooled, r_esc 0.90 | 100.1 | 181.6 | 137.0 | winding 1.17× | FAIL |
| ESC cooled, r_esc 0.60 | 78.8 | 181.6 | 137.0 | winding 1.17× | FAIL |
| exposed 40 mm can only | 157.2 | 161.6 | 117.1 | ESC 1.57× | FAIL |
| r_esc 0.60 + exposed 40 mm can | 78.8 | 161.6 | 117.1 | winding 1.04× | FAIL |
| hub-mounted | 157.2 | 305.5 | 262.0 | stator 2.18× | FAIL |

- **Binding node: ESC first** (157.2 vs 100 °C, 1.57×), **then winding** (181.6 vs 155 °C,
  1.17×). Cooling the ESC alone moves the limit to the winding; the winding is not fixed by
  any ESC change.
- **First transient limit:** stator at **32.0 s**; pack reaches 60 °C at **36.5 s**
  (35.4 s at sag).
- The brief's `r_sa ≤ 0.238 K/W` and `r_esc ≤ 0.911 K/W` are the **2664 W** thresholds
  (`thermal_solver.json`). At **2700 W** they tighten to **`r_sa ≤ 0.2315 K/W`** and
  **`r_esc ≤ 0.8981 K/W`** (sag: 0.2308 / 0.8981). Even the exposed-40 mm can
  (r_sa 0.2523) misses the winding threshold; a bigger can/better cooling **and**
  r_esc ≤ 0.898 K/W are both required.
- **Hub-mounted is far worse** (stator 262 °C): the motor must stay in the airstream, not
  buried in the hub.

---

## What is met, what is not, at 2.7 kW

| gate | state |
|---|---|
| 2700 W per motor (16200 W total) | **NOT MET as hardware stands** — exceeds 60 A/phase design/burst; needs 70 A continuous ESC + spreader |
| ESC copper (18/18 phases, 18 µm) | **MET** at 65.1 A worst phase; **short of 2700 W** by 1.0 A nominal / 2.0 A at sag |
| ESC thermal | **FAIL** — 157.2 vs 100 °C; board-only continuous 26.8–52.0 A |
| Fan fit | **FAIL** — 131.91 mm design target does not fit the 91.41 mm cavity or the 172 × 139 mm fuselage as a pair in either circular or flattened section; only the 87.6 mm rotor (in the flattened 84.9 × 95.9 mm shipped ducts) fits today |
| Thermal, winding | **FAIL** — 181.6 vs 155 °C; needs r_sa ≤ 0.2315 K/W (present 0.3152) |
| Thermal, ESC | **FAIL** — 157.2 vs 100 °C; needs r_esc ≤ 0.8981 K/W (present 1.70) |
| Pack at 2.7 kW, 8.1 Ah | 45.7 C > 45 C; 9.16 Ah fixes C-rate but not ESC current |
| 60 A per motor x 6 (copper) | **MET** — 65.1 A worst phase at 18 µm (newest board); 499 unconnected, 17 clearance pairs, 15 A BEC still fail |

**Bottom line:** 2.7 kW is a defensible target, but it is **not** satisfied by the current
ESC (needs 70 A continuous/phase + spreader), **not** satisfied by the current fan
(131.91 mm does not fit), and **not** thermally closed (ESC 157 °C, winding 182 °C; needs
r_esc ≤ 0.898 K/W and r_sa ≤ 0.231 K/W). None of these is a stale-number artefact — all
three were re-measured against the newest evidence this round.

---

## Provenance and self-check

`round59_hardware_gates.py` reads the owning files read-only and hashes them into
`round59_hardware_gates.json:provenance`. Test: `test_round59_hardware_gates.py` (in this
directory, committed with the script) asserts the pinned numbers above; it was run **red**
before the script existed and **green** after, and re-run green after the copper-shortfall
and aggregate-convention fields were added (red on record for those four assertions first).
Green re-run at 2026-12-25 07:48 IST: 41 checks, exit 0.

Newest evidence read this round:
- `D:\ep-audit-evidence\esc-current-place\REPORT.md`, `04_current.json`
- `D:\ep-audit-evidence\esc-motor-demand\REPORT.md`, `derive.py`
- `D:\CodeProjects\drone-arm\hardware\esc\rev_b\manufacturing\DEFECTS.md` (2026-12-25)
- `D:\CodeProjects\drone-arm\docs\hardware\ESC_CURRENT_CEILING.md`
- `edf2/code/thermal_solver.py`, `electrical_solver.py`, `power_closure.json`,
  `duct_design.json`, `duct_geometry.json`, `diameter_audit.json`, `_checkpoint_r58.txt`
- `geometry/stage1_blade.stl`, `stage1_rotor.stl`
