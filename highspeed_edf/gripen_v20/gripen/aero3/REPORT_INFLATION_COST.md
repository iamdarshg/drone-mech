# What a near-wall rebuild would actually cost

The next step in `HANDOFF.md` §6 item 8(f) is to rebuild the near-wall region to a
target y⁺. This document costs that accurately, because the first estimate I made
was wrong by two orders of magnitude and would have wrongly ruled it out.

## The bad estimate, and why it was wrong

I first estimated cells-per-layer as `wetted_area / h²`, i.e. the **isotropic**
count. That gave 9.98e7 prisms for a y⁺-60 stack and I nearly wrote "this machine
cannot do it".

An inflation stack is not isotropic. Prism cells are skinny towers: their
tangential size is fixed by the **surface mesh**, and only their wall-normal
height follows the growth law. The honest count is

    prisms = (number of surface triangles) × (number of layers)

Measured surface: 195,490 aircraft triangles over 1.4496 m² ≈
7.4152e-06 m² each, equivalent edge 4.138 mm.

## What that means physically

At a y⁺-60 target the first cell is 226 µm tall while the tangential spacing is
4.14 mm, i.e. an aspect ratio of about 18. That is **normal for a wall-function
inflation stack**, not a defect. The current mesh has the opposite disease: cells
of median height 0.86 mm whose tangential size varies with the voxel lattice, so
aspect ratio and shape quality are uncontrolled and 26,572 faces end up starved.

## Corrected cost

`u_tau = V_inf sqrt(Cf/2)` with V_inf = 83.9 m/s, ν = 1.5e-5, Cf = 0.0045 →
u_tau = 3.9797 m/s. Stack sized to reach the current wall p90 thickness
(2.438681e-03 m), so the prisms hand over to the existing interior.

| target | first cell | growth | layers | stack | prisms |
|---|---|---|---|---|---|
| y⁺ 60 | 226.15 µm | 1.10 | 8 | 2.59 mm | 1,563,920 |
| **y⁺ 60** | **226.15 µm** | **1.15** | **7** | **2.50 mm** | **1,368,430** |
| y⁺ 60 | 226.15 µm | 1.20 | 7 | 2.92 mm | 1,368,430 |
| y⁺ 30 | 113.08 µm | 1.15 | 11 | 2.75 mm | 2,150,390 |
| y⁺ 5 | 18.85 µm | 1.15 | 22 | 2.59 mm | 4,300,780 |
| y⁺ 1 | 3.77 µm | 1.15 | 33 | 2.51 mm | 6,451,170 |

## Verdict

- **A y⁺ 30–60 wall-function stack is affordable on this machine**: 1.37M prisms
  for y⁺ 60 (4.5× the current 307,169 cells; 8.05× the 169,966 wall tets it
  replaces). That is a few-GB meshing job, not a several-hundred-GB one.
- **A wall-resolved y⁺ ≈ 1 stack is a different problem**, not a setting: 6.5M
  prisms and 3.77 µm first cells on a 1.6 m body. The layer count is not the
  obstacle; the surface mesh would have to be refined to match, which multiplies
  the triangle count and the total again.
- The earlier `area/h²` figure (9.98e7) was wrong by ~70× and is retracted here
  rather than quietly dropped.

## What this does NOT establish

- It does not say the rebuild will fix the divergence. It says the rebuild is
  affordable, so it can be tried. The evidence that the wall basis is broken is
  in `REPORT_WALL_YP.md` (y⁺ 0.38 to 13,188 on one surface with no growth
  layers); whether that is the *trigger* remains unproven.
- It does not address the farfield. The domain is ±3.2 × ±2.6 × ±2.8 m around a
  body of 1.600 m length and 0.402 m MAC, i.e. exactly **2.400 m of margin on
  every side** = **1.50 body lengths** = **5.97 MAC**. Refined: the usual rule of
  thumb is stated in chord lengths downstream (20–50 for a wake), which for this
  airframe means 8–20 m, so 2.4 m is short by roughly 3–8×. I first wrote "~4
  chord lengths" here, which was wrong twice: the number is 5.97 MAC, and
  chord-based and MAC-based are not interchangeable. That is a separate defect
  and rebuilding the wall does not fix it.
- Cell counts are estimates from the mean triangle area. A real inflation mesher
  will add prisms at corners and edges where the surface is not locally flat, so
  treat 1.37M as a lower bound.
