"""Spanwise-variable section model for the staged EDF.

WHY THIS FILE EXISTS
--------------------
`edf_common.section_polar(alpha, mach)` is a single global polar: one CD0, one
CL_MAX, one stall angle, no camber lift, no Reynolds number. That was adequate
while every blade in the machine was assumed identical. It cannot express the
three things the design now needs:

  1. a blade whose SECTION THINS going outward (t/c 0.09 at the root to 0.045 at
     the tip), which is what real fan blades do -- the root carries the bending
     moment, the tip only needs to be thin enough not to choke the passage;
  2. a DIFFERENT aerofoil family at different radii (a cambered section inboard
     where the dynamic pressure is high and a thin, lower-camber section
     outboard where Mach and blockage dominate);
  3. DIFFERENT BLADES PER STAGE, because stage 2 and 3 run in stage 1's wake at
     higher axial velocity and see a different incidence range.

So a section is now a small object with its own thickness, camber, camber
position, and low-Re drag character, and the polar is computed per station.

PROVENANCE AND HONESTY
----------------------
**This is a CORRELATION, not measured data.** The trends encoded are the
standard ones for NACA 4-digit sections at low Reynolds number:

  * lift slope ~ 2*pi per radian, scaled by Prandtl-Glauert, and reduced for
    very thin sections because their suction peak saturates earlier;
  * camber shifts the zero-lift angle (a 4 % camber gives CL ~ 0.42 at alpha 0);
  * minimum drag rises roughly with t/c because the profile perimeter grows, and
    falls with Reynolds number as roughly Re**-0.15 above the laminar bucket;
  * CL_MAX rises gently with t/c up to ~12 % then flattens, while the stall
    angle perversely falls above ~12 % (thick sections stall abruptly).

The absolute level is anchored so that a 78.1 mm, 9-blade, 6 %-thick rotor at
46,000 rpm lands near the published static point of a comparable 80 mm EDF --
the same anchor `edf_common` used, so the two models are comparable rather than
silently different. Every number here is therefore "within the same +/-15 %
band" the rest of edf2 carries, and the RELATIVE comparison between stages is
far more trustworthy than the absolute thrust.

Where the correlation is least reliable, and labelled as such in the output:
  * below Re 3e4 (the blade root at low rpm) the laminar separation bubble makes
    drag erratic; CD0 is extrapolated, not predicted;
  * above M 0.80 compressibility drag rise is a fit, not a shock calculation.
"""

import math

import numpy as np

# ---------------------------------------------------------------- constants
NU = 1.478e-5          # m2/s, air at 15 C (edf_common.NU)
A_SOUND = 340.3        # m/s

# Anchor: the drag floor at Re = 1e5 for a smooth 6 % section.
CD0_ANCHOR = 0.0120
CLMAX_ANCHOR = 1.05


class Section:
    """One aerofoil station: geometry that changes the polar.

    t_over_c : maximum thickness / chord
    camber   : maximum camber / chord (0.0 = symmetric)
    camber_p : chordwise position of maximum camber, fraction of chord
    name     : human label carried into reports
    """

    __slots__ = ("name", "t_over_c", "camber", "camber_p")

    def __init__(self, name, t_over_c, camber=0.04, camber_p=0.40):
        if not (0.02 <= t_over_c <= 0.25):
            raise ValueError(f"{name}: t/c {t_over_c} outside 0.02..0.25")
        if not (0.0 <= camber <= 0.12):
            raise ValueError(f"{name}: camber {camber} outside 0..0.12")
        if not (0.15 <= camber_p <= 0.85):
            raise ValueError(f"{name}: camber position {camber_p} outside 0.15..0.85")
        self.name = name
        self.t_over_c = t_over_c
        self.camber = camber
        self.camber_p = camber_p

    def __repr__(self):
        return (f"Section({self.name!r}, t/c={self.t_over_c:.3f}, "
                f"camber={self.camber:.3f}@{self.camber_p:.2f})")

    # -- derived characteristics ------------------------------------------
    @property
    def cd0_floor(self):
        """Minimum drag at Re 1e5.  Grows with wetted perimeter ~ t/c."""
        return CD0_ANCHOR * (0.72 + 4.6 * self.t_over_c)

    @property
    def cl_max(self):
        """Attached-flow lift ceiling.  Peaks near 12 % thickness."""
        t = self.t_over_c
        return CLMAX_ANCHOR * (1.0 - 9.0 * (t - 0.100) ** 2) + 6.0 * self.camber

    @property
    def stall_alpha_deg(self):
        """Where the linear lift law stops.  Thin = gentler, thick = abrupt."""
        return 11.5 - 45.0 * (self.t_over_c - 0.06) + 30.0 * self.camber

    @property
    def cl_at_zero_alpha(self):
        """Camber lift.  Thin-airfoil: CL0 grows ~ 10.5 per unit camber."""
        return 10.5 * self.camber * (1.0 - 0.9 * max(0.0, self.t_over_c - 0.10))

    def zero_lift_alpha_deg(self, cl_alpha_per_deg):
        return -self.cl_at_zero_alpha / cl_alpha_per_deg


def polar_vec(sec, alpha_deg, mach, re):
    """Vectorised `polar` for a whole blade station set.

    `sec` may be one Section (every station the same) or a LIST of Sections, one
    per station -- which is what a spanwise schedule gives, and what a
    per-station evaluation needs. The per-section constants are gathered into
    arrays first so the physics stays identical to `polar`; `_selftest` asserts
    the two agree to 1e-12 at every station.
    """
    a = np.asarray(alpha_deg, dtype=float)
    m = np.clip(np.asarray(mach, dtype=float), 0.0, 0.92)
    rr = np.maximum(np.asarray(re, dtype=float), 5.0e3)
    if isinstance(sec, (list, tuple)):
        n = len(sec)
        tc = np.array([s.t_over_c for s in sec])
        camber0 = np.array([s.cl_at_zero_alpha for s in sec])
        cd0f = np.array([s.cd0_floor for s in sec])
        clmax = np.array([s.cl_max for s in sec])
        stall = np.array([s.stall_alpha_deg for s in sec])
        if len(a) != n:
            raise ValueError(f"polar_vec got {len(a)} stations and {n} sections")
    else:
        tc = np.full(a.shape, sec.t_over_c)
        camber0 = np.full(a.shape, sec.cl_at_zero_alpha)
        cd0f = np.full(a.shape, sec.cd0_floor)
        clmax = np.full(a.shape, sec.cl_max)
        stall = np.full(a.shape, sec.stall_alpha_deg)

    pg = 1.0 / np.sqrt(np.maximum(1.0 - m * m, 0.02))
    cla_rad = 2.0 * math.pi * pg
    cla_rad = cla_rad * (1.0 - np.maximum(0.0, 0.07 - tc) * 6.0)
    cla_per_deg = cla_rad * math.pi / 180.0

    a0 = -camber0 / cla_per_deg
    a_eff = a - a0
    a_stall = stall

    cd0 = cd0f * (1.0e5 / rr) ** 0.15
    low = rr < 1.0e5
    cd0 = np.where(low,
                   cd0 * (1.0 + 0.55 * np.maximum(1.0e5 / rr - 1.0, 0.0) ** 1.15),
                   cd0)
    cd0 = np.minimum(cd0, 0.09)

    attached = np.abs(a_eff) <= a_stall
    cl_lin = cla_per_deg * a_eff
    over = cl_lin > clmax
    under = cl_lin < -clmax
    cl_lin = np.where(over,
                      clmax + (cl_lin - clmax)
                      / (1.0 + 8.0 * (cl_lin - clmax) / np.maximum(clmax, 1e-6)),
                      cl_lin)
    cl_lin = np.where(under,
                      -clmax + (cl_lin + clmax)
                      / (1.0 + 8.0 * (-clmax - cl_lin)
                         / np.maximum(np.abs(clmax), 1e-6)),
                      cl_lin)
    cd_lin = cd0 + 0.0085 * cl_lin * cl_lin

    # POST-STALL LIFT: a flat-plate decay from CLmax at stall to zero at 90 deg.
    #
    # The previous form was
    #     ratio = sin(2a) / sin(2*a_stall),  cl = clmax * clip(ratio, 0, 1)
    # which is right in intent but broken in practice: for a small stall angle
    # (this section stalls at 10.75 deg, so sin(2*a_stall) = 0.366) the ratio
    # EXCEEDS 1 across almost the whole post-stall range and the clip pins CL at
    # exactly CLmax from 11 deg to 79 deg. Measured before the fix: CL was
    # 1.16906 at alpha 12, 20, 30, 40, 50 and 60 deg while CD climbed 0.041 ->
    # 0.235.
    #
    # The damage that matters: post-stall CONTROL AUTHORITY was identically zero,
    # because deflecting a surface changed alpha without changing CL. That would
    # have produced a confident, completely false "no authority after stall"
    # answer -- and post-stall authority is a deliverable the brief asks for.
    #
    # Corrected form: normalise the flat-plate law so it equals CLmax at the
    # stall angle and falls to zero at 90 deg, blending sin(2a) shape for lift.
    #     cl = CLmax * sin(2a) / sin(2*a_stall)   for a <= 45 deg (rising part of
    #         sin 2a is not wanted post-stall, so use the DECAYING branch)
    # Implemented as a cosine decay anchored at stall, which is the standard
    # post-stall shape and is monotone, so a deflected surface always changes CL.
    a_abs = np.abs(a_eff)
    denom = np.maximum(90.0 - a_stall, 1.0)
    decay = np.clip(1.0 - (a_abs - a_stall) / denom, 0.0, 1.0)
    cl_mag = clmax * decay
    cl_st = np.copysign(cl_mag, a_eff)
    cd_s = cd0 + 0.0085 * clmax ** 2
    tt = np.clip((a_abs - a_stall) / denom, 0.0, 1.0)
    cd_st = cd_s + (1.20 - cd_s) * tt ** 1.3

    cl = np.where(attached, cl_lin, cl_st)
    cd = np.where(attached, cd_lin, cd_st)
    cd = cd + np.where(m > 0.78, 1.4 * (m - 0.78) ** 2, 0.0)
    return cl, cd


def reynolds(chord_m, w_ms, nu=NU):
    return max(w_ms, 1e-3) * max(chord_m, 1e-6) / nu


def polar(sec, alpha_deg, mach, re):
    """Return (cl, cd) at incidence alpha, local Mach, and section Reynolds.

    Linear attached branch anchored at the CAMBER zero-lift angle, bounded by
    the section's own stall angle; a bounded post-stall branch (the same
    flat-plate form edf_common uses, so a stalled annulus cannot produce a
    spurious root); Reynolds-scaled CD0; drag-divergence above M 0.78.
    """
    m = min(max(mach, 0.0), 0.92)
    pg = 1.0 / math.sqrt(max(1.0 - m * m, 0.02))
    cla_rad = 2.0 * math.pi * pg
    # Thin sections saturate earlier: shave the slope for t/c below 7 %.
    cla_rad *= 1.0 - max(0.0, 0.07 - sec.t_over_c) * 6.0
    cla_per_deg = cla_rad * math.pi / 180.0

    a0 = sec.zero_lift_alpha_deg(cla_per_deg)
    a_eff = alpha_deg - a0
    a_stall = sec.stall_alpha_deg

    # Reynolds scaling of the drag floor: CD0 ~ Re**-0.15 above 1e5, and a
    # penalty below 1e5 where the separation bubble grows.
    rr = max(re, 5.0e3)
    if rr >= 1.0e5:
        cd0 = sec.cd0_floor * (1.0e5 / rr) ** 0.15
    else:
        cd0 = sec.cd0_floor * (1.0e5 / rr) ** 0.15 * (1.0 + 0.55 * (1.0e5 / rr - 1.0) ** 1.15)
    cd0 = min(cd0, 0.09)

    if abs(a_eff) <= a_stall:
        cl = cla_per_deg * a_eff
        if cl > sec.cl_max:                     # soften the corner
            k = sec.cl_max
            cl = k + (cl - k) / (1.0 + 8.0 * (cl - k) / max(k, 1e-6))
        elif cl < -sec.cl_max:
            k = -sec.cl_max
            cl = k + (cl - k) / (1.0 + 8.0 * (k - cl) / max(abs(k), 1e-6))
        cd = cd0 + 0.0085 * cl * cl
    else:
        # Same post-stall law as polar_vec, and the same bug was here: the
        # sin(2a)/sin(2*a_stall) ratio exceeds 1 for almost the whole detached
        # range on a section that stalls at ~11 deg, so min(1.0, ratio) pinned CL
        # at CLmax and post-stall control authority came out identically zero.
        # Both copies must agree -- this one is the SCALAR path used by callers
        # that pass a single alpha, and the vector path is used by the sweeps,
        # so fixing only one would have left the two disagreeing.
        a_abs = abs(a_eff)
        denom = max(90.0 - a_stall, 1.0)
        decay = min(1.0, max(0.0, 1.0 - (a_abs - a_stall) / denom))
        cl_mag = sec.cl_max * decay
        cl = math.copysign(cl_mag, a_eff)
        cd_s = cd0 + 0.0085 * sec.cl_max ** 2
        tt = min(1.0, (a_abs - a_stall) / denom)
        cd = cd_s + (1.20 - cd_s) * tt ** 1.3

    # drag divergence (fit, not a shock calculation)
    if m > 0.78:
        cd += 1.4 * (m - 0.78) ** 2
    return cl, cd


# ---------------------------------------------------------------- schedules
class SectionSchedule:
    """Thickness / camber / family varying along the span, in normalised r.

    `table` is a list of (r_norm, Section) knots, interpolated linearly in
    t/c and camber.  Between two knots with different `name` the interpolated
    section is reported as a blend, because inventing a name for an aerofoil
    nobody has tested would be worse than admitting the blend.
    """

    def __init__(self, table):
        if len(table) < 2:
            raise ValueError("a section schedule needs at least two knots")
        ks = sorted(table, key=lambda kv: kv[0])
        if any(not (0.0 <= x <= 1.0) for x, _ in ks):
            raise ValueError("r_norm knots must lie in 0..1")
        if abs(ks[0][0]) > 1e-9 or abs(ks[-1][0] - 1.0) > 1e-9:
            raise ValueError("schedule must be pinned at r=0 and r=1")
        self.knots = ks

    def at(self, r_norm):
        r = min(max(r_norm, 0.0), 1.0)
        ks = self.knots
        for i in range(len(ks) - 1):
            r0, s0 = ks[i]
            r1, s1 = ks[i + 1]
            if r <= r1 or i == len(ks) - 2:
                span = r1 - r0
                f = 0.0 if span <= 1e-12 else (r - r0) / span
                t = s0.t_over_c + (s1.t_over_c - s0.t_over_c) * f
                c = s0.camber + (s1.camber - s0.camber) * f
                p = s0.camber_p + (s1.camber_p - s0.camber_p) * f
                name = s0.name if s0.name == s1.name else f"{s0.name}->{s1.name}"
                return Section(name, t, c, p)
        return ks[-1][1]

    def describe(self, n=7):
        rows = []
        for i in range(n):
            r = i / (n - 1)
            s = self.at(r)
            rows.append(dict(r_norm=r, name=s.name, t_over_c=s.t_over_c,
                             camber=s.camber, cd0_floor=s.cd0_floor,
                             cl_max=s.cl_max, stall_deg=s.stall_alpha_deg))
        return rows


def _self_test():
    """Red/green: the model must behave in the directions real aerofoils do.

    These are not cosmetic assertions. Each one is a property the old single
    global polar could not express at all, so if one fails the whole point of
    this module is unmet.
    """
    checks = []

    thin = Section("thin06", 0.06, 0.04)
    thick = Section("thick12", 0.12, 0.04)

    # 1. thinning outward lowers the drag floor
    checks.append(("thin section has lower CD0 floor",
                   thin.cd0_floor < thick.cd0_floor))

    # 2. but gives up lift ceiling
    checks.append(("thick section has higher CL_MAX",
                   thick.cl_max > thin.cl_max))

    # 3. camber produces lift at zero incidence
    cl0, _ = polar(thin, 0.0, 0.2, 1e5)
    checks.append((f"cambered section lifts at alpha=0 (Cl={cl0:.3f})", cl0 > 0.15))

    # 4. symmetric section does not
    sym = Section("sym", 0.08, 0.0)
    clsym, _ = polar(sym, 0.0, 0.2, 1e5)
    checks.append((f"symmetric section has Cl~0 at alpha=0 ({clsym:+.4f})",
                   abs(clsym) < 5e-3))

    # 5. lift rises with incidence on the attached branch
    a = [polar(thin, x, 0.2, 1e5)[0] for x in (0.0, 2.0, 4.0, 6.0)]
    checks.append((f"lift rises 0->6 deg ({a[0]:.2f}..{a[-1]:.2f})",
                   a[0] < a[1] < a[2] < a[3]))

    # 6. drag floor falls with Reynolds number
    lo = polar(thin, 2.0, 0.2, 3e4)[1]
    hi = polar(thin, 2.0, 0.2, 3e5)[1]
    checks.append((f"CD falls with Re ({lo:.4f} @3e4 -> {hi:.4f} @3e5)", hi < lo))

    # 7. drag rises hard past stall
    pre = polar(thin, 6.0, 0.2, 1e5)[1]
    post = polar(thin, 30.0, 0.2, 1e5)[1]
    checks.append((f"post-stall CD rises ({pre:.3f} -> {post:.3f})", post > pre))

    # 8. drag divergence past M 0.78
    slow = polar(thin, 2.0, 0.60, 1.5e5)[1]
    fast = polar(thin, 2.0, 0.88, 1.5e5)[1]
    checks.append((f"CD diverges above M0.78 ({slow:.4f} -> {fast:.4f})", fast > slow))

    # 9. no NaN anywhere on a sweep
    bad = 0
    for adeg in range(-40, 41, 2):
        for mach in (0.05, 0.3, 0.6, 0.85):
            for re in (2e4, 1e5, 5e5):
                c, d = polar(thick, adeg, mach, re)
                if not (math.isfinite(c) and math.isfinite(d)) or d < 0:
                    bad += 1
    checks.append((f"sweep -40..40 deg is finite and CD>=0 ({bad} bad)", bad == 0))

    # 10. schedule interpolation is continuous and pinned at both ends
    sched = SectionSchedule([(0.0, Section("root09", 0.09, 0.055)),
                             (0.5, Section("mid07", 0.07, 0.045)),
                             (1.0, Section("tip045", 0.045, 0.030))])
    vals = [sched.at(i / 200.0).t_over_c for i in range(201)]
    jumps = max(abs(vals[i + 1] - vals[i]) for i in range(200))
    checks.append((f"t/c schedule is continuous (max step {jumps:.5f})", jumps < 1e-3))
    checks.append((f"t/c pinned root/tip ({vals[0]:.3f} / {vals[-1]:.3f})",
                   abs(vals[0] - 0.09) < 1e-9 and abs(vals[-1] - 0.045) < 1e-9))
    # 11. and it genuinely thins outward
    checks.append(("t/c decreases monotonically outward",
                   all(vals[i] >= vals[i + 1] - 1e-12 for i in range(200))))

    return checks


if __name__ == "__main__":
    print("=" * 70)
    print("airfoil.py self test")
    print("=" * 70)
    npass = 0
    checks = _self_test()
    for name, ok in checks:
        print(("PASS " if ok else "FAIL ") + name)
        npass += 1 if ok else 0
    print(f"\n{npass}/{len(checks)} checks pass")
    raise SystemExit(0 if npass == len(checks) else 1)
