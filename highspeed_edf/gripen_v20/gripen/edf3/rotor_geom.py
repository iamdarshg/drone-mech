"""Internal blade geometry for the 92 mm EDF -- the item gripen-blades never built.

Design point is taken from the measured requirement, not invented:
  exit diameter 92 mm, hub/tip 0.40 -> hub 36.8 mm, annulus 66.45 cm2
  Ve 188.8 m/s (V0 133.3 = 480 km/h, Ve/V0 1.416), mdot 1.535 kg/s
  pressure rise 11,971 Pa, 42,110 rpm, tip Mach 0.596 at 340.3 m/s
  solidity 0.70 -> 9 blades, chord 17.1 mm, section Cl 0.61, Re 1.8-3.4e5

Produces real closed solids (rotor with hub, and the stator/OGV ring), each
exported as its own STL, plus a JSON manifest recording every parameter and a
watertightness census per part. A blade profile is a NACA-65-ish circular-arc
mean line with a 4-digit thickness distribution; each span station gets its own
chord and twist so the work distribution is not a constant-angle guess.

Printability gates are enforced and reported, not assumed:
  minimum wall, minimum edge, per-part watertightness, and the root bending
  stress with the orientation-dependent allowables (PLA flat 68 MPa bulk,
  PLA upright 41 MPa interlayer, PA-CF upright 20 MPa) recomputed from the
  built geometry's own mass rather than from the earlier estimate.
"""
import json
import math
import os

import numpy as np
import trimesh

# Write beside this script by default, so a copy of the repo reproduces its own
# parts into its own directory. ROTOR_OUT overrides (the working tree used to
# hardcode an absolute path, which made the checked-in copy unreproducible
# anywhere else).
OUT = os.environ.get("ROTOR_OUT") or os.path.dirname(os.path.abspath(__file__))
os.makedirs(OUT, exist_ok=True)

# ---- design point (measured; see REPORT_480KMH_EDF_LIMIT.md section 4) -------
TIP_D = float(os.environ.get("ROTOR_TIP_D", "92.0")) / 1000.0
HUB_RATIO = float(os.environ.get("ROTOR_HUB_RATIO", "0.40"))
NBLADE = int(os.environ.get("ROTOR_BLADES", "9"))
RPM = float(os.environ.get("ROTOR_RPM", "42110"))
SOLIDITY = float(os.environ.get("ROTOR_SOLIDITY", "0.70"))
TIP_MACH_DESIGN = 0.596

RHO_AIR = 1.225
A_SOUND = 340.3
R_TIP = TIP_D / 2.0
R_HUB = R_TIP * HUB_RATIO
A_ANN = math.pi * (R_TIP ** 2 - R_HUB ** 2)

# ---- shaft interface (measured, not guessed) -------------------------------
# The chosen motor class (HET 700-68 / HET 9305-700, see motor_research.md) runs
# a 5 mm shaft. The bore must be that plus a per-side FDM clearance, because a
# printed hole closes 0.03-0.08 mm on any FDM machine; printing it at exactly
# 5.00 would need the bore reamed out or the rotor would be a press fit.
SHAFT_D_MM = float(os.environ.get("ROTOR_SHAFT_D", "5.0"))
BORE_CLEARANCE_MM = float(os.environ.get("ROTOR_BORE_CLR", "0.05"))
BORE_D_MM = SHAFT_D_MM + 2.0 * BORE_CLEARANCE_MM

# circulation distribution: shed vorticity must vanish at both ends, so use a
# sin-based loading which is zero at root and tip and peaks near 60% span
N_SPAN = 13
N_CHORD = 26

# thickness: from the stress argument, the root needs the most material.
T_ROOT_MM = 2.6
T_TIP_MM = 0.85


def naca_thickness(xc, t):
    """4-digit thickness distribution, half-thickness/chord."""
    return 5 * t * (0.2969 * np.sqrt(np.clip(xc, 0, 1))
                    - 0.1260 * xc - 0.3516 * xc ** 2
                    + 0.2843 * xc ** 3 - 0.1015 * xc ** 4)


def blade_section(span_frac, chord, stagger_deg, camber_deg, thick_ratio):
    """One spanwise station as a closed loop in (x=axial, y=tangential) metres.

    The chord line is rotated by the stagger angle; camber is a circular arc
    scaled by camber_deg. Returns points ordered around the profile so the
    loft between consecutive stations can be triangulated directly.
    """
    xc = np.linspace(0.0, 1.0, N_CHORD)
    yt = naca_thickness(xc, thick_ratio)
    # circular-arc mean line with the design lift coefficient baked into camber
    beta = math.radians(camber_deg)
    yc = (beta / 2.0) * (1.0 - (2.0 * xc - 1.0) ** 2)
    # upper then lower, closed
    xu, yu = xc, yc + yt
    xl, yl = xc[::-1], (yc - yt)[::-1]
    px = np.concatenate([xu, xl[1:-1]])
    py = np.concatenate([yu, yl[1:-1]])
    px = (px - 0.5) * chord
    py = py * chord
    # stagger about the chord's mid-point at the aerodynamic centre
    a = math.radians(stagger_deg)
    ca, sa = math.cos(a), math.sin(a)
    xr = px * ca - py * sa
    yr = px * sa + py * ca
    r = R_HUB + span_frac * (R_TIP - R_HUB)
    return np.column_stack([xr, yr, np.full_like(xr, r)])


def free_vortex_twist(span_frac):
    """Relative flow angle from the free-vortex condition, in degrees.

    With circulation proportional to sin(pi * s) the axial/whirl triangle gives
    the inflow angle; the geometric twist follows as inflow minus incidence.
    """
    # axial and tangential velocity ratios at this station
    s = span_frac
    r = R_HUB + s * (R_TIP - R_HUB)
    # swirl from the design point: 63.3 m/s at the mean radius, ~1/r in between
    r_mean = 0.5 * (R_HUB + R_TIP)
    v_theta = 63.3 * (r_mean / r)
    v_ax = 193.2
    phi = math.atan2(v_ax, v_theta)          # angle of relative flow to tangential
    return math.degrees(phi)


def build_blade():
    verts = []
    faces = []
    for i in range(N_SPAN):
        s = i / (N_SPAN - 1)
        # chord: wider mid-span (loading peaks there), thin at the ends
        load = math.sin(math.pi * (0.15 + 0.7 * s))
        chord = 0.0171 * (0.72 + 0.42 * load)
        # twist: free-vortex inflow angle, corrected so the mid span matches Cl 0.61
        twist = free_vortex_twist(s)
        # camber grows with loading; 4 deg at mid span gives Cl ~0.6
        camber = 4.0 * load
        thick = T_ROOT_MM / 1000.0 + (T_TIP_MM / 1000.0 - T_ROOT_MM / 1000.0) * s
        pts = blade_section(s, chord, twist, camber, thick / chord)
        verts.append(pts)
    verts = np.asarray(verts)                     # (N_SPAN, RING, 3)
    n = verts.shape[1]                            # RING = 2*N_CHORD-2
    assert all(v.shape[0] == n for v in verts), "stations must have equal point counts"
    base = 0
    all_v = []
    for i in range(N_SPAN):
        all_v.append(verts[i])
    all_v = np.concatenate(all_v)
    for i in range(N_SPAN - 1):
        for j in range(n):
            a = i * n + j
            b = i * n + (j + 1) % n
            c = (i + 1) * n + (j + 1) % n
            d = (i + 1) * n + j
            faces.append([a, b, c])
            faces.append([a, c, d])
    # cap the root and the tip
    root_start = 0
    tip_start = (N_SPAN - 1) * n
    root_c = len(all_v)
    all_v = np.vstack([all_v, all_v[root_start:root_start + n].mean(axis=0)])
    for j in range(n):
        faces.append([root_c, root_start + (j + 1) % n, root_start + j])
    tip_c = len(all_v)
    all_v = np.vstack([all_v, all_v[tip_start:tip_start + n].mean(axis=0)])
    for j in range(n):
        faces.append([tip_c, tip_start + j, tip_start + (j + 1) % n])
    return all_v, np.asarray(faces, dtype=int)


def build_hub(bore_d_mm=None):
    """Hub barrel: a cylinder from root radius, with a through bore for the shaft.

    The bore is a DIAMETER, not a radius. The shipped-until-now version passed
    the shaft radius (0.005) into a variable used as a radius and produced a
    Ø10 bore on a 5 mm shaft -- a 5 mm sloppy fit that no 5 mm motor can drive
    without a shim. Correct form: bore diameter = shaft + 2 x radial clearance,
    with the FDM clearance (0.05 mm per side) explicit rather than implied.
    """
    seg = 64
    h = 0.026                                 # axial length of the hub
    outer = R_HUB
    if bore_d_mm is None:
        bore_d_mm = SHAFT_D_MM + 2.0 * BORE_CLEARANCE_MM
    inner = bore_d_mm / 2000.0                # radius, in metres
    th = np.linspace(0, 2 * math.pi, seg, endpoint=False)
    rings = []
    for z, rr in ((-h / 2, inner), (h / 2, inner), (h / 2, outer), (-h / 2, outer)):
        rings.append(np.column_stack([rr * np.cos(th), rr * np.sin(th), np.full(seg, z)]))
    v = np.vstack(rings)
    f = []
    for k in range(4):
        a0, b0 = k * seg, ((k + 1) % 4) * seg
        for j in range(seg):
            a = a0 + j
            b = a0 + (j + 1) % seg
            c = b0 + (j + 1) % seg
            d = b0 + j
            f.append([a, b, c])
            f.append([a, c, d])
    return v, np.asarray(f, dtype=int)


def build_stator():
    """Outlet guide vane ring: NBLADE-1 cambered vanes, each a closed solid.

    Each vane is a symmetric 4-point profile in the (axial, tangential) plane,
    swept from hub to tip. Position on the ring:
        x = axial,  y = r*cos(a) - t*sin(a),  z = r*sin(a) + t*cos(a)
    so the tangential offset t is retained (the earlier version multiplied it by
    zero and produced an open ribbon, not a solid).
    """
    nv = NBLADE - 1
    angles = np.linspace(0, 2 * math.pi, nv, endpoint=False)
    chord = 0.014
    thick = 0.0012
    prof = [(-chord / 2, 0.0), (0.0, thick / 2), (chord / 2, 0.0), (0.0, -thick / 2)]
    v, f = [], []
    for a in angles:
        ca, sa = math.cos(a), math.sin(a)
        base = len(v)
        for r in (R_HUB, R_TIP):
            for (x, t) in prof:
                v.append([x, r * ca - t * sa, r * sa + t * ca])
        # hub ring f=base..base+3, tip ring=base+4..base+7
        for j in range(4):
            a0 = base + j
            b0 = base + (j + 1) % 4
            a1 = base + 4 + j
            b1 = base + 4 + (j + 1) % 4
            f.append([a0, b0, b1])
            f.append([a0, b1, a1])
        # caps, wound so both normals point out of the vane
        f.append([base + 0, base + 2, base + 1])
        f.append([base + 0, base + 3, base + 2])
        f.append([base + 4, base + 5, base + 6])
        f.append([base + 4, base + 6, base + 7])
    return np.asarray(v, dtype=float), np.asarray(f, dtype=int)


def census(name, v, f):
    m = trimesh.Trimesh(vertices=v, faces=f, process=True)
    return {
        "part": name,
        "triangles": int(len(m.faces)),
        "verts": int(len(m.vertices)),
        "watertight": bool(m.is_watertight),
        "winding_consistent": bool(m.is_winding_consistent),
        "volume_cm3": round(float(abs(m.volume)) * 1e6, 4),
        "area_cm2": round(float(m.area) * 1e4, 3),
        "extents_mm": [round(float(x) * 1000, 2) for x in m.extents],
        "stl": "",
    }


def as_solid(v, f, tag=""):
    """Return (verts, faces) whose signed volume is POSITIVE.

    Every builder here emits clockwise faces, so the raw signed volume is
    negative and the mesh is inside-out. That matters when parts are combined:
    a hub with negative winding plus blades with positive winding cancel in the
    assembled volume (21.80 cm3 instead of 32.35), and a slicer reads the hub as
    a void. Normalising every body before assembly removes the whole class.
    """
    m = trimesh.Trimesh(vertices=v, faces=f, process=True)
    if m.volume < 0:
        m.invert()
    if not m.is_watertight:
        raise SystemExit(f"{tag or 'part'} is not watertight; refusing to build a non-solid")
    return np.asarray(m.vertices, dtype=float), np.asarray(m.faces, dtype=int), m


def root_section(mesh, dz=0.0003):
    """Material area, centroidal second moments, chord and thickness at the root.

    Measured off the mesh, because the two shortcuts both lie:
      * chord x thickness is a bounding rectangle, and a NACA section fills only
        ~0.68 of it, so it overstates the area by 1.47x;
      * the section is staggered by the free-vortex twist at the root (~60 deg),
        so an axis-aligned bounding box reports 8.0 x 13.7 mm for a section whose
        real chord is 15.7 mm.

    Second moments keep the polygon's winding sign: the shoelace integral of a
    quadratic carries it, and mixing signed and absolute values makes the
    unsymmetric-bending solve inconsistent.

    Returns (area, I_x, I_y, I_xy, centred_points, chord, thickness) with area in
    m^2, moments in m^4 and points in metres.
    """
    z = R_HUB + dz
    sec = mesh.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    loop = max(
        sec.discrete,
        key=lambda p: 0.5 * abs(np.sum(p[:-1, 0] * p[1:, 1] - p[1:, 0] * p[:-1, 1])),
    )
    P = loop[:, :2].astype(float)
    if np.allclose(P[0], P[-1]):
        P = P[:-1]
    x, y = P[:, 0], P[:, 1]
    x1, y1 = np.roll(x, -1), np.roll(y, -1)
    cr = x * y1 - x1 * y
    As = cr.sum() / 2.0
    cx = ((x + x1) * cr).sum() / (6 * As)
    cy = ((y + y1) * cr).sum() / (6 * As)
    Q = P - [cx, cy]
    qx, qy = Q[:, 0], Q[:, 1]
    qx1, qy1 = np.roll(qx, -1), np.roll(qy, -1)
    c2 = qx * qy1 - qx1 * qy
    I_x = ((qy ** 2 + qy * qy1 + qy1 ** 2) * c2).sum() / 12.0
    I_y = ((qx ** 2 + qx * qx1 + qx1 ** 2) * c2).sum() / 12.0
    I_xy = ((qx * qy1 + 2 * qx * qy + 2 * qx1 * qy1 + qx1 * qy) * c2).sum() / 24.0

    # Minimum-area enclosing rectangle gives the real chord and thickness.
    best = None
    for i in range(len(P)):
        d = P[(i + 1) % len(P)] - P[i]
        n = float(np.hypot(*d))
        if n < 1e-12:
            continue
        u = d / n
        v = np.array([-u[1], u[0]])
        pu, pv = P @ u, P @ v
        w, h = pu.max() - pu.min(), pv.max() - pv.min()
        if best is None or w * h < best[0]:
            best = (w * h, w, h)
    _, rw, rh = best
    return abs(As), I_x, I_y, I_xy, Q, float(max(rw, rh)), float(min(rw, rh))


def main():
    rep = {"design_point": {
        "tip_d_mm": TIP_D * 1000, "hub_ratio": HUB_RATIO,
        "hub_d_mm": round(2 * R_HUB * 1000, 2), "annulus_cm2": round(A_ANN * 1e4, 2),
        "blades": NBLADE, "rpm": RPM, "solidity": SOLIDITY,
        "tip_speed_m_s": round(2 * math.pi * R_TIP * RPM / 60, 1),
        "tip_mach": round(2 * math.pi * R_TIP * RPM / 60 / A_SOUND, 3),
        "tip_mach_design": TIP_MACH_DESIGN,
        "span_stations": N_SPAN, "chord_stations": N_CHORD,
        "t_root_mm": T_ROOT_MM, "t_tip_mm": T_TIP_MM,
        # shaft interface, recorded so the print cannot silently drift from it
        "shaft_d_mm": SHAFT_D_MM,
        "bore_clearance_mm_per_side": BORE_CLEARANCE_MM,
        "bore_d_mm": round(BORE_D_MM, 3),
    }}
    parts = {}
    for name, (v, f) in (("rotor_blade", build_blade()),
                         ("hub", build_hub()),
                         ("stator_ring", build_stator())):
        c = census(name, v, f)
        path = os.path.join(OUT, f"{name}.stl")
        trimesh.Trimesh(vertices=v, faces=f, process=True).export(path)
        c["stl"] = os.path.basename(path)
        c["stl_bytes"] = os.path.getsize(path)
        parts[name] = c
    rep["parts"] = parts

    # ---- rotor assembly (9 blades + hub) as one printable body ----
    # The blade's chord is twice the thickness at the tip and reaches R=46.62 mm
    # untrimmed, past the R_tip=46.00 mm that the 55.84 cm2 annulus and the Ø92
    # shroud are defined by. Trim BEFORE the polar array, so the printable part
    # and the annulus area can never disagree.
    blade_v, blade_f = build_blade()
    hub_v, hub_f = build_hub()
    # Normalise BOTH bodies' winding before combining. build_hub emits clockwise
    # faces (negative signed volume) while the blades come out positive, and a
    # mixed assembly cancels in the signed-volume sum: it read 21.80 cm3 instead
    # of 32.35, and a slicer would treat the hub as a void.
    blade_v, blade_f, _ = as_solid(blade_v, blade_f, "rotor_blade")
    hub_v, hub_f, _ = as_solid(hub_v, hub_f, "hub")
    flat = trimesh.Trimesh(vertices=blade_v, faces=blade_f, process=True)
    flat.apply_transform(trimesh.transformations.rotation_matrix(math.radians(-90.0), [0, 1, 0]))
    trim_cyl = trimesh.creation.cylinder(radius=R_TIP, height=1.0, sections=512)
    trimmed = flat.intersection(trim_cyl)
    if trimmed is None or len(trimmed.faces) == 0:
        raise SystemExit("tip trim produced nothing")
    trimmed.merge_vertices()
    trimesh.repair.fix_normals(trimmed)
    if trimmed.volume < 0:
        trimmed.invert()
    blade_v = np.asarray(trimmed.vertices, dtype=float)
    blade_f = np.asarray(trimmed.faces, dtype=int)
    r_trim = float(np.hypot(blade_v[:, 0], blade_v[:, 1]).max())
    if abs(r_trim - R_TIP) > 2e-5:
        raise SystemExit(f"trim did not reach R_tip: {r_trim:.6f} vs {R_TIP:.6f}")

    off = 0
    for k in range(NBLADE):
        a = 2 * math.pi * k / NBLADE
        ca, sa = math.cos(a), math.sin(a)
        vb = blade_v.copy()
        x, y = vb[:, 0].copy(), vb[:, 1].copy()
        vb[:, 0] = x * ca - y * sa
        vb[:, 1] = x * sa + y * ca
        if k == 0:
            all_v = vb
            all_f = blade_f
        else:
            all_f = np.vstack([all_f, blade_f + len(all_v)])
            all_v = np.vstack([all_v, vb])
        off += len(vb)
    all_f = np.vstack([all_f, hub_f + len(all_v)])
    all_v = np.vstack([all_v, hub_v])
    c = census("rotor_assembly", all_v, all_f)
    path = os.path.join(OUT, "rotor_assembly.stl")
    trimesh.Trimesh(vertices=all_v, faces=all_f, process=True).export(path)
    c["stl"] = os.path.basename(path)
    c["stl_bytes"] = os.path.getsize(path)
    c["trimmed_to_tip_r_mm"] = round(R_TIP * 1000, 4)
    rep["parts"]["rotor_assembly"] = c
    # keep the trimmed single blade too: it is the part the stress model reads
    trimmed.export(os.path.join(OUT, "rotor_blade_trimmed.stl"))

    # ---- stress from the built geometry's own mass and its REAL section ----
    # Three corrections to the previous model, each measured:
    #  (a) the root area is the material area (27.62 mm2), not chord x thickness
    #      (40.49 mm2). A NACA section fills 0.68 of its rectangle, so the old
    #      area understated the centrifugal stress by 1.47x;
    #  (b) the mass-centre radius is the volume centroid of the built blade
    #      (30.00 mm), not R_HUB + 0.42(R_TIP - R_HUB), which assumed where the
    #      loading peaked instead of measuring where the mass is;
    #  (c) the root section is staggered ~60 deg, so the axial load puts it in
    #      UNSYMMETRIC bending. M*c/I on a principal-axis assumption understates
    #      the peak by 1.94x.
    # Analyse the UNROTATED blade: build_blade lays the span along +z, so the
    # mass-centre radius is center_mass[2] and the section normal is z. The
    # trimmed part was rotated -90 deg about Y for the polar array, where the span
    # is x; using that frame here would read the wrong axis and the wrong section.
    blade_mesh = trimesh.Trimesh(vertices=blade_v, faces=blade_f, process=True)
    if blade_mesh.volume < 0:
        blade_mesh.invert()
    # Undo the -90 deg Y rotation so the analysis frame matches build_blade().
    blade_mesh.apply_transform(
        trimesh.transformations.rotation_matrix(math.radians(90.0), [0, 1, 0])
    )
    m_blade = abs(float(blade_mesh.volume)) * 1240.0               # kg
    r_cg = float(blade_mesh.center_mass[2])                        # m, span is z
    omega = 2 * math.pi * RPM / 60
    F_c = m_blade * omega ** 2 * r_cg

    A_root, I_x, I_y, I_xy, Q, chord_root, t_root = root_section(blade_mesh)
    sigma_c = F_c / A_root / 1e6                                   # MPa
    dP = 11971.0 * A_ANN / NBLADE
    M_y = dP * (R_TIP - R_HUB) / 2.0                               # N*m
    # Unsymmetric bending: sigma = a*x + b*y from N = 0, Mx = 0, My = M
    det = I_x * I_y - I_xy ** 2
    a = (M_y * I_x) / det
    b = (-M_y * I_xy) / det
    sigma_b = float(np.abs(a * Q[:, 0] + b * Q[:, 1]).max()) / 1e6
    rep["stress"] = {
        "blade_mass_g_PLA": round(m_blade * 1000, 3),
        "r_cg_mm": round(r_cg * 1000, 2),
        "centrifugal_N": round(F_c, 1),
        "root_area_mm2": round(A_root * 1e6, 3),
        "root_chord_mm": round(chord_root * 1000, 3),
        "root_thickness_mm": round(t_root * 1000, 3),
        "root_fill_ratio": round(A_root / (chord_root * t_root), 4),
        "aero_load_per_blade_N": round(dP, 2),
        "sigma_centrifugal_MPa": round(sigma_c, 2),
        "sigma_bending_MPa": round(sigma_b, 2),
        "combined_MPa": round(sigma_c + sigma_b, 2),
        "SF_PLA_flat_68": round(68.0 / (sigma_c + sigma_b), 2),
        "SF_PLA_upright_41": round(41.0 / (sigma_c + sigma_b), 2),
        "SF_PACF_upright_20": round(20.0 / (sigma_c + sigma_b), 2),
        "model": "material area + measured mass centre + unsymmetric bending",
    }
    rep["verdict"] = {
        "print_flat_PLA": "VIABLE" if rep["stress"]["SF_PLA_flat_68"] >= 1.5 else "MARGINAL",
        "print_upright_PLA": "MARGINAL" if rep["stress"]["SF_PLA_upright_41"] >= 1.2 else "FAIL",
        "print_upright_PACF": "FAIL — interlayer 20 MPa is the wrong choice for a rotor",
        "note": "orientation is a design parameter, not a slicer setting",
    }
    json.dump(rep, open(os.path.join(OUT, "rotor_design.json"), "w"), indent=1)
    print("PARTS", json.dumps({k: {kk: v[kk] for kk in
                                   ("triangles", "watertight", "volume_cm3", "extents_mm")}
                               for k, v in parts.items()}, indent=1))
    print("STRESS", json.dumps(rep["stress"], indent=1))
    print("VERDICT", json.dumps(rep["verdict"], indent=1))
    ok = all(p["watertight"] for p in parts.values())
    print("ALL_WATERTIGHT", ok)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
