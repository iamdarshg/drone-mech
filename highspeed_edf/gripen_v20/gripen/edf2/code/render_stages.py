"""Render the three staged rotors and the duct station diagram.

Produces, under edf2/geometry/:
  stage{1,2,3}_iso.png    one solid per stage, three-quarter view
  staged_stack.png        all three on the shaft, cut away, showing the stages
  blade_sections.png      the aerofoil at hub / mid / tip for each stage
  duct_stations.png       the duct cross-section with the three stage planes

The section plot is the one that shows the actual design claim (thickness
falling outward, camber rising per stage), so it is drawn from the same JSON
the solver and the loft read rather than from a separate sketch.
"""

import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import matplotlib                                   # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt                     # noqa: E402
import pyvista as pv                                # noqa: E402

import airfoil                                      # noqa: E402
import stage_geometry as G                          # noqa: E402
import staged_blades as S                           # noqa: E402

GEO = os.path.join(os.path.dirname(HERE), "geometry")
report = {}


def load_stage(k):
    return pv.read(os.path.join(GEO, f"stage{k}_rotor.stl"))


def framed_camera(mesh, azimuth_deg=35.0, elevation_deg=24.0, zoom=1.0,
                  margin=2.35):
    """Camera placed from the mesh's own bounding sphere.

    The STL is written in MILLIMETRES, so a hand-typed camera one metre away is
    inside the solid and the frame shows a corner of a blade (which is exactly
    what the first attempt rendered). Deriving the distance from the geometry
    means the framing cannot be wrong for a different rotor size.
    """
    b = mesh.bounds                     # xmin,xmax,ymin,ymax,zmin,zmax
    centre = np.array([(b[0] + b[1]) / 2.0, (b[2] + b[3]) / 2.0,
                       (b[4] + b[5]) / 2.0])
    radius = 0.5 * math.sqrt((b[1] - b[0]) ** 2 + (b[3] - b[2]) ** 2
                             + (b[5] - b[4]) ** 2)
    dist = margin * radius / max(zoom, 1e-6)
    az, el = math.radians(azimuth_deg), math.radians(elevation_deg)
    pos = centre + dist * np.array([math.cos(el) * math.cos(az),
                                    math.cos(el) * math.sin(az),
                                    math.sin(el)])
    return [tuple(pos), tuple(centre), (0.0, 0.0, 1.0)]


def coverage_fraction(mesh, pl):
    """Fraction of the frame covered by the solid, via a silhouette threshold.

    This is the gate that would have caught the first attempt, where a camera
    inside the solid produced a frame that was 96 % background. A render is only
    evidence if the subject is actually in it.
    """
    img = pl.screenshot(return_img=True)
    rgb = img[:, :, :3].astype(np.int16)
    bg = np.array([244, 241, 234], dtype=np.int16)
    diff = np.abs(rgb - bg).sum(axis=2)
    return float((diff > 30).mean()), img


def render_stage(k, mesh, path):
    pl = pv.Plotter(off_screen=True, window_size=(1400, 900))
    pl.set_background("#f4f1ea")
    pl.add_mesh(mesh, color="#2f4858", specular=0.45, specular_power=28,
                smooth_shading=True, metallic=0.15)
    pl.camera_position = framed_camera(mesh)
    pl.add_text(f"stage {k}", position="upper_left", font_size=15,
                color="#1d2b33")
    pl.show_axes()
    cov, img = coverage_fraction(mesh, pl)
    pl.screenshot(path)
    pl.close()
    return cov


def render_stack(meshes, path):
    pl = pv.Plotter(off_screen=True, window_size=(1500, 950))
    pl.set_background("#f4f1ea")
    colours = ["#2f4858", "#7d8f9c", "#a8b8c2"]
    # The stages must be spaced by their OWN axial extent. A blade at pitch
    # 70 deg projects roughly c*sin(beta) along the axis -- 30 to 40 mm for these
    # chords -- so a fixed 17 mm gap made the rotors intersect and the render
    # showed blades passing through one another.
    z = 0.0
    combined = None
    for k, m in meshes:
        shifted = m.copy()
        shifted.translate((0.0, 0.0, z), inplace=True)
        pl.add_mesh(shifted, color=colours[(k - 1) % 3], specular=0.5,
                    specular_power=30, smooth_shading=True)
        combined = shifted if combined is None else combined.merge(shifted)
        b = shifted.bounds
        z += (b[5] - b[4]) + 9.0          # one blade depth plus a 9 mm gap
    report["stage_offsets_z_mm"] = z
    pl.camera_position = framed_camera(combined, azimuth_deg=40.0,
                                       elevation_deg=18.0, margin=3.5)
    pl.add_text("three stages, six independent motors", position="upper_left",
                font_size=14, color="#1d2b33")
    pl.show_axes()
    cov, img = coverage_fraction(combined, pl)
    pl.screenshot(path)
    pl.close()
    return cov


def plot_sections(path, pitches):
    # One row per stage, not one column per stage. The sections are ~10:1 wide
    # each, so side-by-side panels with equal aspect collapse to half-inch
    # ribbons and the label text lands on top of the curve -- which is what the
    # first version rendered.
    fig, axes = plt.subplots(3, 1, figsize=(15.0, 9.4), facecolor="#f4f1ea")
    for ax, k in zip(axes, sorted(S.STAGE_BLADES)):
        spec = S.STAGE_BLADES[k]
        ax.set_facecolor("#f4f1ea")
        for frac, ls, lw in ((0.0, "-", 2.2), (0.5, "--", 1.7), (1.0, ":", 1.7)):
            sec = spec["sections"].at(frac)
            loop = G.section_loop(sec, n_pt=90)
            xs = [p[0] for p in loop]
            ys = [p[1] for p in loop]
            ax.plot(xs, ys, ls, color="#2f4858", lw=lw,
                    label=f"r/R {frac:.1f}   t/c {sec.t_over_c:.3f}   "
                          f"camber {sec.camber:.3f}   {sec.name}")
            ax.fill_between(xs, ys, 0.0, color="#2f4858", alpha=0.05)
        ax.set_aspect("equal")
        ax.set_xlim(-0.01, 1.01)
        ax.set_ylim(-0.035, 0.105)
        ax.grid(alpha=0.22, lw=0.6)
        ax.set_ylabel("y/c", fontsize=9)
        ax.set_title(f"stage {k}:  {spec['B']} blades,  ctip {spec['ctip']:.2f},  "
                     f"pitch {math.degrees(pitches[k][0]):.1f}deg at hub -> "
                     f"{math.degrees(pitches[k][-1]):.1f}deg at tip",
                     fontsize=11.5, color="#1d2b33", loc="left")
        ax.legend(fontsize=8.6, loc="upper right", ncol=3, framealpha=0.92,
                  edgecolor="#c9c2b4")
    axes[-1].set_xlabel("chordwise x/c", fontsize=9.5)
    fig.suptitle("spanwise-variable aerofoils: each blade thins outward, "
                 "camber rises stage to stage", fontsize=13.5, color="#1d2b33",
                 y=0.985)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(path, dpi=130)
    plt.close(fig)


def plot_duct(path, pitches, va_ref):
    """Duct cross-section, flow bottom to top: three rotor stations, the hub,
    and the contraction to the nozzle."""
    fig, ax = plt.subplots(figsize=(13.0, 8.6), facecolor="#f4f1ea")
    ax.set_facecolor("#f4f1ea")
    R = S.D_ROTOR / 2.0 * 1000.0
    r_hub = S.R_HUB * 1000.0
    gap = 26.0
    wall = R + (S.D_DUCT - S.D_ROTOR) / 2.0 * 1000.0
    stations = []
    for i, k in enumerate(sorted(S.STAGE_BLADES)):
        z = i * gap
        stations.append(z)
        ax.plot([-R, -r_hub], [z, z], color="#2f4858", lw=5, solid_capstyle="butt")
        ax.plot([r_hub, R], [z, z], color="#2f4858", lw=5, solid_capstyle="butt")
        b = pitches[k]
        # degrees, not radians: formatting a radian value with :.0f prints
        # "1" for every stage, which is a false statement in a figure.
        ax.annotate(f"stage {k}   B={S.STAGE_BLADES[k]['B']}   "
                    f"pitch {math.degrees(b[0]):.1f}deg hub -> "
                    f"{math.degrees(b[-1]):.1f}deg tip",
                    xy=(R + 3.0, z), fontsize=10, va="center", color="#1d2b33")
    z0, z3 = stations[0], stations[-1]
    top, bot = z3 + gap * 0.72, z0 - gap * 0.55
    # hub: one continuous body through all three stages
    ax.add_patch(plt.Rectangle((-r_hub, bot + 4.0), 2 * r_hub,
                               (top - 4.0) - (bot + 4.0),
                               facecolor="#c9b79a", edgecolor="#8a7455", lw=1.2,
                               alpha=0.85))
    # duct walls
    for sx in (-1.0, 1.0):
        ax.plot([sx * wall, sx * wall], [bot, top - 8.0], color="#1d2b33", lw=2.6)
        # nozzle contraction
        ax.plot([sx * wall, sx * (wall - 1.6)], [top - 8.0, top],
                color="#1d2b33", lw=2.6)
        # inlet lip
        ax.plot([sx * wall, sx * (wall + 2.4)], [bot, bot - 3.0],
                color="#1d2b33", lw=2.6)
    ax.annotate("inlet", xy=(0, bot - 9.0), ha="center", fontsize=11.5,
                color="#1d2b33")
    ax.annotate("", xy=(0, bot - 4.0), xytext=(0, bot - 7.5),
                arrowprops=dict(arrowstyle="->", color="#1d2b33", lw=1.8))
    ax.annotate(f"nozzle: exit/fan area = {S.A_NOZZLE_RATIO:.2f}",
                xy=(0, top + 7.0), ha="center", fontsize=11.5, color="#1d2b33")
    ax.annotate("", xy=(0, top + 4.0), xytext=(0, top + 0.5),
                arrowprops=dict(arrowstyle="->", color="#8a3b2f", lw=2.2))
    ax.annotate(f"rotor {S.D_ROTOR*1000:.1f} mm, duct {S.D_DUCT*1000:.1f} mm, "
                f"hub {S.R_HUB*2*1000:.1f} mm",
                xy=(0, bot - 15.0), ha="center", fontsize=10, color="#4a5560")
    ax.set_aspect("equal")
    ax.set_xlim(-wall - 10, wall + 62)
    ax.set_ylim(bot - 20, top + 13)
    ax.axis("off")
    ax.set_title(f"staged duct: {S.N_DUCTS} ducts x {S.STAGES_PER_DUCT} stages, "
                 f"{S.N_MOTORS} independent motors, no shaft between stages",
                 fontsize=13.5, color="#1d2b33", pad=14)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def main():
    pitches, va_ref = S.design_pitches()
    meshes = []
    covs = {}
    for k in sorted(S.STAGE_BLADES):
        m = load_stage(k)
        meshes.append((k, m))
        out = os.path.join(GEO, f"stage{k}_iso.png")
        covs[f"stage{k}"] = render_stage(k, m, out)
        print(f"wrote {out}  (subject covers {covs[f'stage{k}']*100:.1f}% of frame)")
    out = os.path.join(GEO, "staged_stack.png")
    covs["stack"] = render_stack(meshes, out)
    print(f"wrote {out}  (subject covers {covs['stack']*100:.1f}% of frame)")
    out = os.path.join(GEO, "blade_sections.png")
    plot_sections(out, pitches)
    print(f"wrote {out}")
    out = os.path.join(GEO, "duct_stations.png")
    plot_duct(out, pitches, va_ref)
    print(f"wrote {out}")

    # a render is evidence only if the subject is in it: the first attempt put
    # the camera inside the solid and drew a single blade corner on 96 %
    # background while every other gate stayed green.
    print()
    ok = 0
    checks = [(f"{name} fills a useful part of the frame", 0.12 <= c <= 0.92,
               f"{c*100:.1f}%") for name, c in covs.items()]
    for name, passed, detail in checks:
        print(f"{'PASS' if passed else 'FAIL'} {name}  ({detail})")
        ok += bool(passed)
    print(f"\n{ok}/{len(checks)} render checks pass")
    return 0 if ok == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())