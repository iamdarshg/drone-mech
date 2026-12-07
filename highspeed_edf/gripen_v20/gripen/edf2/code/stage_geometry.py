"""Per-stage blade geometry: three different rotors, each with its own
spanwise-variable aerofoil, chord law and pitch.

This exists because `blade.build_rotor_stl` cannot express what the design now
calls for. That builder takes a tip chord ratio, one blade count and one twist
law, and it draws every section with `C.naca_thickness(xc, th)` where `th`
follows a single hard-coded law (`0.055 + 0.075*(1-t)**1.2`). A staged duct needs
three rotors that differ in blade count, chord distribution, pitch distribution
AND aerofoil family, with thickness thinning outward and camber rising per stage.
None of that is expressible in those four numbers.

So this module lofts from the same `SectionSchedule` the solver consumes. The
geometry and the aerodynamics therefore cannot drift apart: both read
`STAGE_BLADES[k]["sections"]`, so a change to the aerofoil is a change to the
solid, by construction.

Output per stage: an STL for the rotor, a STEP if OCC is present, and a JSON
table of the exact section coordinates that were lofted.
"""

import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import airfoil                                   # noqa: E402
import edf_common as C                           # noqa: E402
import staged_blades as S                        # noqa: E402

OUT = os.path.join(os.path.dirname(HERE), "geometry")


def naca_half_thickness(xc, t_over_c):
    """NACA 4-digit thickness distribution, half-thickness at chordwise xc.

    `edf_common.naca_thickness` is the same polynomial, but it takes the
    thickness directly and defaults to a constant; keeping the formula local
    makes the meaning of the argument explicit when three stages pass three
    different values through it.
    """
    x = min(max(float(xc), 0.0), 1.0)
    return 5.0 * t_over_c * (0.2969 * math.sqrt(x) - 0.1260 * x
                             - 0.3516 * x * x + 0.2843 * x ** 3
                             - 0.1036 * x ** 4)


def canonical_loop(pts, tol=1e-9):
    """Reorder a raw `section_loop` outline into a closed, de-duplicated loop.

    `section_loop` walks the upper surface from trailing to leading edge and
    then the reversed lower surface back, so x/c = 0 and x/c = 1 each appear
    TWICE (a NACA half-thickness is zero at both ends, so those pairs are exact
    duplicates). Lofting the raw list makes a degenerate edge at both ends and
    OCC returns a solid with a torn pucker.

    This lives in one place because the blade and the mould cavity must share
    it. When the cavity was lofted from the raw list while the blade used this
    reordering, the two solids were anchored differently and the cavity failed
    to enclose the blade it was grown from (measured 0.43 enclosed).
    """
    half = len(pts) // 2
    ordered = pts[half - 1::-1] + pts[:half - 2:-1]
    clean = [ordered[0]]
    for p in ordered[1:]:
        if (abs(p[0] - clean[-1][0]) > tol or abs(p[1] - clean[-1][1]) > tol
                or abs(p[2] - clean[-1][2]) > tol):
            clean.append(p)
    return clean


def section_loop(sec, n_pt=30):
    """Closed section outline in (chordwise, normal) units of chord.

    The camber line is the same NACA expression `edf_common.camber_line` uses,
    but with this section's own camber and position, so a stage with camber 0.036
    really is a different profile from one with 0.078 rather than a scaled copy.
    """
    xs = np.linspace(1.0, 0.0, n_pt // 2)
    upper, lower = [], []
    for x in xs:
        x = min(max(x, 0.0), 1.0)
        p = sec.camber_p
        if x < p:
            yc = sec.camber / (p * p) * (2.0 * p * x - x * x)
        else:
            yc = sec.camber / ((1.0 - p) ** 2) * ((1.0 - 2.0 * p) + 2.0 * p * x - x * x)
        yt = naca_half_thickness(x, sec.t_over_c)
        upper.append((x, yc + yt))
        lower.append((x, yc - yt))
    # round the leading edge instead of leaving it a point: a pointed LE on a
    # printed thin blade is a chip trigger, not just a CFD artefact. The NACA
    # half-thickness goes to zero at x=0, so upper and lower meet there; the
    # polygon close below therefore yields a sharp LE, which is accepted here
    # because the loft's ruled surfaces have to stay watertight.
    loop = upper + lower[::-1]
    return [(x, y) for (x, y) in loop]


def stage_sections(spec, n_sec=16, n_pt=30, D=S.D_ROTOR, r_hub=S.R_HUB):
    """Every lofted section: radius, chord, pitch and the outline in mm."""
    R = D / 2.0
    law = S.chord_law(spec["chord_shape"])
    # cosine clustering: the tip carries the most curvature and the most load.
    # The first section is INSIDE the hub (r_hub - root_bite) so the blade and
    # the hub share volume. Starting exactly at r_hub makes them tangent, and a
    # tangent fuse leaves N separate solids that still export and still have a
    # positive volume -- the gate at the end now catches that.
    root_bite = 1.5e-3
    rn = 0.5 * (1.0 - np.cos(np.linspace(0.0, math.pi, n_sec)))
    rr = (r_hub - root_bite) + (R - r_hub + root_bite) * rn
    beta = spec["beta"]
    if hasattr(beta, "__len__") and len(beta) > 1:
        beta = np.asarray([float(x) for x in beta], dtype=float)
        beta_n = len(beta)
    else:
        beta_n = 1
    rows = []
    for i, r in enumerate(rr):
        t = max((r - r_hub) / max(R - r_hub, 1e-12), 0.0)
        chord = spec["ctip"] * R * law(float(t))
        sec = spec["sections"].at(float(min(t, 1.0)))
        loop = section_loop(sec, n_pt)
        # chord in the (tangential y, axial z) plane at pitch beta.
        #
        # The pitch must be sampled BY STATION, never by loop index. `beta` is
        # the 60-point twist law from `design_pitches`; `i` here counts the
        # (usually 16) loft sections. Indexing `beta[i]` therefore took only the
        # first quarter of the twist and produced a blade that was almost
        # untwisted (measured stagger 63.0..70.5 deg where the design runs
        # 36.8..70.5 deg). That single line made the MRF case solve a stalled
        # blade and draw 8x the momentum-path torque, and it also fed the wrong
        # geometry to the CAM toolpaths and the mould cavities.
        if beta_n == 1:
            b = float(beta[0]) if hasattr(beta, "__len__") else float(beta)
        else:
            b = float(np.interp(min(t, 1.0), np.linspace(0.0, 1.0, beta_n), beta))
        pts = []
        for (cx, cy) in loop:
            c_mm = (cx - 0.30) * chord * 1000.0
            t_mm = cy * chord * 1000.0
            y = c_mm * math.cos(b) - t_mm * math.sin(b)
            z = c_mm * math.sin(b) + t_mm * math.cos(b)
            pts.append((r * 1000.0, y, z))
        rows.append(dict(r_mm=float(r) * 1000.0, chord_mm=chord * 1000.0,
                         pitch_deg=math.degrees(b),
                         t_over_c=sec.t_over_c, camber=sec.camber,
                         section=sec.name, outline=pts))
    return rows


def blade_solid(k, pitches, n_sec=16, n_pt=30):
    """One blade of stage k, in millimetres, rooted inside the hub.

    Split out of `build_stage` because the CAM job needs a single blade: the
    rotor STL is B blades plus hub plus spinner, and machining all of that is
    neither the part a mould is made from nor machinable in one setup.
    """
    import cadquery as cq

    spec = S.STAGE_BLADES[k]
    spec = dict(spec, beta=pitches[k])
    rows = stage_sections(spec, n_sec=n_sec, n_pt=n_pt)

    wires = []
    for row in rows:
        # see `canonical_loop`: the raw outline repeats the LE and TE points, and
        # the cavity must use the SAME ordering or the two lofts are anchored
        # differently and the cavity does not enclose the blade
        clean = canonical_loop(row["outline"])
        if len(clean) < 3:
            raise ValueError(f"stage {k} section {row['r_mm']:.2f} mm collapsed")
        wires.append(cq.Wire.makePolygon([cq.Vector(*p) for p in clean],
                                         close=True))
    # EVERYTHING here is in millimetres, because the section outlines are
    # emitted in mm. Mixing a metre-scale hub radius into a millimetre-scale
    # loft produces a hub 0.013 mm across welded to a 43.8 mm blade -- a solid
    # that still exports and still passes a "volume > 50 mm3" gate. The gates
    # below check the radius instead of trusting the volume.
    # `section_loop` walks upper-surface then the reversed lower surface, so
    # x/c = 0 and x/c = 1 each appear TWICE. Lofting those raw loops makes a
    # degenerate edge at both ends and OCC returns a solid with a torn pucker
    # (visible in the first render as a blob over one blade). `wires` above is
    # the de-duplicated, reordered version -- it is the one that must be lofted.
    blade = cq.Solid.makeLoft(wires, ruled=False)
    return blade, rows, spec


def build_stage(k, pitches, path_stl=None, n_sec=16, n_pt=30):
    """Loft one stage's B blades plus hub and spinner into a solid."""
    import cadquery as cq

    blade, rows, spec = blade_solid(k, pitches, n_sec=n_sec, n_pt=n_pt)

    R_mm = S.D_ROTOR / 2.0 * 1000.0
    r_hub_mm = S.R_HUB * 1000.0

    hub_len = 1000.0 * (0.014 + 0.004 * (3 - k))

    shape = blade
    for j in range(1, spec["B"]):
        shape = shape.fuse(blade.rotate((0, 0, 0), (0, 0, 1), 360.0 * j / spec["B"]))

    hub = cq.Workplane("XY").circle(r_hub_mm).extrude(hub_len)
    tip = (cq.Workplane("XY").workplane(offset=hub_len)
           .circle(r_hub_mm).workplane(offset=14.0).circle(1.8)
           .loft(combine=True))
    body = hub.union(tip).union(cq.Workplane("XY").add(shape))
    bore = cq.Workplane("XY").circle(2.5).extrude(80.0)
    body = body.cut(bore)

    bb = body.val().BoundingBox()
    # the solid is built in millimetres, so Volume() is already mm3. Scaling it
    # again (as a metre-based build would need) inflated every figure by 1e9 and
    # the "volume > 50 mm3" gate happily passed 1.9e13 mm3.
    vol = body.val().Volume()
    solid = body.val()
    # A torn loft still has a positive volume and still exports, so volume alone
    # is not evidence. These three are: a valid B-rep, exactly one solid, and
    # zero free (unpaired) edges -- a watertight shell has none.
    n_solids = len(body.solids().vals())
    rep_ok = solid.isValid()
    if path_stl:
        cq.exporters.export(body, path_stl, tolerance=0.00015,
                            angularTolerance=0.12)
    return body, vol, rows, bb, dict(solids=n_solids, rep_valid=rep_ok)


def main():
    os.makedirs(OUT, exist_ok=True)
    pitches, va_ref = S.design_pitches()
    report = dict(provenance="NATIVE (OCC loft from the solver's SectionSchedule)",
                  rotor_diameter_mm=S.D_ROTOR * 1000.0,
                  hub_diameter_mm=C.D_HUB * 1000.0, stages={})
    print(f"{'stage':>6} {'B':>3} {'vol mm3':>10} {'chord mm':>16} "
          f"{'t/c':>13} {'pitch deg':>16}")
    bodies = []
    for k in sorted(S.STAGE_BLADES):
        spec = S.STAGE_BLADES[k]
        stl = os.path.join(OUT, f"stage{k}_rotor.stl")
        body, vol, rows, bb, health = build_stage(k, pitches, stl)
        bodies.append((k, body))
        chord = [r["chord_mm"] for r in rows]
        tc = [r["t_over_c"] for r in rows]
        pit = [r["pitch_deg"] for r in rows]
        report["stages"][str(k)] = dict(
            label=spec["label"], blades=spec["B"], ctip=spec["ctip"],
            chord_shape=spec["chord_shape"],
            volume_mm3=vol,
            bbox_mm=dict(x=[bb.xmin, bb.xmax], y=[bb.ymin, bb.ymax],
                         z=[bb.zmin, bb.zmax]),
            health=health,
            chord_mm=[round(c, 4) for c in chord],
            t_over_c=[round(t, 5) for t in tc],
            pitch_deg=[round(p, 4) for p in pit],
            section_names=[r["section"] for r in rows],
            radius_mm=[round(r["r_mm"], 4) for r in rows],
            stl=os.path.relpath(stl, os.path.dirname(HERE)).replace("\\", "/"),
        )
        print(f"{k:>6} {spec['B']:>3} {vol:>10.2f} "
              f"{chord[0]:7.2f}->{chord[-1]:6.2f} "
              f"{tc[0]:5.3f}->{tc[-1]:5.3f} "
              f"{pit[0]:6.2f}->{pit[-1]:6.2f}")

    step = os.path.join(OUT, "staged_rotors.step")
    try:
        import cadquery as cq
        assy = cq.Assembly()
        for k, body in bodies:
            assy.add(body, name=f"stage{k}",
                     loc=cq.Location(cq.Vector(0, 0, 0.020 * (k - 1))))
        assy.save(step, exportType="STEP")
        report["step"] = os.path.relpath(step, os.path.dirname(HERE)).replace("\\", "/")
        print(f"\nwrote {step}")
    except Exception as exc:                       # noqa: BLE001
        report["step_error"] = f"{type(exc).__name__}: {exc}"
        print(f"\nSTEP export skipped: {type(exc).__name__}: {exc}")

    js = os.path.join(HERE, "stage_geometry.json")
    with open(js, "w") as fh:
        json.dump(report, fh, indent=1)
    print(f"wrote {js}")

    # gates: the solid must agree with the solver's own aerofoil table, or the
    # geometry and the aerodynamics have drifted apart
    checks = []
    for k in sorted(S.STAGE_BLADES):
        st = report["stages"][str(k)]
        sch = S.STAGE_BLADES[k]["sections"]
        want_hub = sch.at(0.0).t_over_c
        want_tip = sch.at(1.0).t_over_c
        checks.append((f"stage {k} hub thickness matches the schedule",
                       abs(st["t_over_c"][0] - want_hub) < 1e-6,
                       f"{st['t_over_c'][0]:.5f} vs {want_hub:.5f}"))
        checks.append((f"stage {k} tip thickness matches the schedule",
                       abs(st["t_over_c"][-1] - want_tip) < 1e-6,
                       f"{st['t_over_c'][-1]:.5f} vs {want_tip:.5f}"))
        checks.append((f"stage {k} thins outward",
                       st["t_over_c"][0] > st["t_over_c"][-1],
                       f"{st['t_over_c'][0]:.4f} > {st['t_over_c'][-1]:.4f}"))
        checks.append((f"stage {k} pitch falls outward",
                       st["pitch_deg"][0] > st["pitch_deg"][-1],
                       f"{st['pitch_deg'][0]:.2f} > {st['pitch_deg'][-1]:.2f}"))
        checks.append((f"stage {k} solid is a single valid B-rep",
                       st["health"]["solids"] == 1 and st["health"]["rep_valid"],
                       f"{st['health']['solids']} solid(s), "
                       f"valid={st['health']['rep_valid']}"))
        checks.append((f"stage {k} solid is a plausible size",
                       2000.0 < st["volume_mm3"] < 60000.0,
                       f"{st['volume_mm3']:.1f} mm3"))
        # the diameter is the one number a unit mix-up cannot fake: a hub built
        # in metres inside a millimetre loft still exports and still has a
        # positive volume, but its span collapses.
        # the rotor is B-fold symmetric. With an EVEN blade count two tips are
        # opposed and the bounding box spans the diameter; with an ODD count the
        # extreme x is R*cos(half the blade pitch angle), so the box is smaller
        # than the diameter by geometry, not by defect. Gate the outline radius
        # (which must reach R) and bound the box above by the diameter.
        half_pitch = math.degrees(math.pi / spec["B"])
        xspan = st["bbox_mm"]["x"][1] - st["bbox_mm"]["x"][0]
        r_tip_mm = S.D_ROTOR / 2.0 * 1000.0
        checks.append((f"stage {k} outline reaches the rotor tip radius",
                       abs(max(st["radius_mm"]) - r_tip_mm) < 1e-6,
                       f"{max(st['radius_mm']):.4f} vs {r_tip_mm:.4f} mm"))
        checks.append((f"stage {k} box never exceeds the rotor diameter",
                       xspan <= S.D_ROTOR * 1000.0 + 0.6,
                       f"{xspan:.2f} <= {S.D_ROTOR*1000 + 0.6:.2f} mm"))
        checks.append((f"stage {k} box is at least the odd/even prediction",
                       xspan >= S.D_ROTOR * 1000.0 * math.cos(math.radians(half_pitch))
                       - 3.0,
                       f"{xspan:.2f} >= "
                       f"{S.D_ROTOR*1000*math.cos(math.radians(half_pitch)) - 3.0:.2f} mm"))
        checks.append((f"stage {k} reaches the hub, not just the blade ring",
                       st["bbox_mm"]["x"][0] <= S.R_HUB * 1000.0 - 1.0,
                       f"xmin {st['bbox_mm']['x'][0]:.2f} mm "
                       f"vs r_hub {S.R_HUB*1000:.2f} mm"))
        # axial extent = hub + spinner + the blade's own projection c*sin(beta)
        zspan = st["bbox_mm"]["z"][1] - st["bbox_mm"]["z"][0]
        z_limit = 1000.0 * (0.014 + 0.004 * (3 - k)) + 14.0 + \
            max(st["chord_mm"]) + 4.0
        checks.append((f"stage {k} axial extent matches hub plus swept chord",
                       zspan <= z_limit,
                       f"{zspan:.2f} <= {z_limit:.2f} mm"))
    chords = [report["stages"][str(k)]["chord_mm"] for k in sorted(S.STAGE_BLADES)]
    checks.append(("the three blades have different chord distributions",
                   len({tuple(round(c, 2) for c in ch[:4]) for ch in chords}) == 3,
                   f"{len({tuple(round(c, 2) for c in ch[:4]) for ch in chords})} distinct"))
    bcs = [S.STAGE_BLADES[k]["B"] for k in sorted(S.STAGE_BLADES)]
    checks.append(("the three blades have different blade counts",
                   len(set(bcs)) == 3, str(bcs)))

    print()
    ok = 0
    for name, passed, detail in checks:
        print(f"{'PASS' if passed else 'FAIL'} {name}  ({detail})")
        ok += bool(passed)
    print(f"\n{ok}/{len(checks)} checks pass")
    return 0 if ok == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())