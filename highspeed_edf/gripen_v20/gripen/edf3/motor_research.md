# EDF + FDM material research — 90–93 mm class

Provenance rule: every number below was read off a page/PDF I actually fetched. A blank
cell means **not stated on page**. "Claim" = manufacturer marketing figure; "measured" =
independent bench test with conditions stated.

Conversions used (1 kgf = 9.80665 N): 6.3 kgf = 61.78 N · 7.0 kgf = 68.65 N · 4.4 kgf =
43.15 N · 4.0 kgf = 39.23 N · 3.0 kgf = 29.42 N · 2.4 kgf = 23.54 N · 2.3 kgf = 22.55 N.

## 1. Schübeler — 93 mm and 90 mm units

| Item | DS-51-DIA HST | DS-51-AXI HDS |
|---|---|---|
| URL | https://www.schubeler.com/product/ds-51-dia-hst/ | https://www.schubeler.com/product/ds-51-axi-hds/ |
| Nominal dia | 93 mm ("casing inside dia 93 mm") | 90 mm (class name only) |
| Blade count | **12** | not stated on page |
| Fan swept area | 51 cm² | |
| Weight | 590 g w/ DSM4335-950; 640 g w/ DSM4341-1050 | 114 g (fan unit) |
| Max speed | | 45,000 rpm |
| Max power (claim) | see ranges below | 4,270 W |
| Max thrust (claim) | see ranges below | 55 N |
| Max exhaust | | 95.6 m/s |
| Max motor dia / shaft | | 39 mm / 5 mm |
| Stated efficiency | total 70–71 % | |

Schübeler published **ranges only** — no per-point current/thrust rows, and both
"Performance Chart" items are images with no extractable numbers:

| Motor | Weight incl. motor | Static thrust | Exhaust | RPM | Electrical input | Cells |
|---|---|---|---|---|---|---|
| DSM4335-950 | 590 g | 41–59 N | 82–98 m/s | 29,300–34,800 | 2.4–4.1 kW | 10–12S 4500 mAh |
| DSM4341-1050 | 640 g | 53–76 N | 93–111 m/s | 33,100–39,400 | 3.5–6.0 kW | 10–12S 6000 mAh |

## 2. Jetfan 90 v2 — two sources that disagree

| Spec | 2012 datasheet PDF | Current product page |
|---|---|---|
| URL | https://www.elefun.dk/Uploads/Docs/32669_Datasheet-JF-90V2-15052012.pdf | https://www.tomjets.com/de/produkt/jetfan-90/ |
| Blade count | 9 (+5 circumflexed stator blades) | 9 (single-blade rotor) |
| Rotor dia | 88.60 mm | |
| Inner dia | 90.00 mm | |
| Outer dia max | 93.00 mm | 92 mm (housing OD) |
| Housing length | 58.50 mm (shroud); 85.3 mm overall | 62 mm |
| Weight | 122 g | 109 g |
| Shaft | | 5 mm |
| Motor dia range | | 36–40 mm |
| Outlet dia | | 75–80 mm |
| Cells / power | 3–12S (11.1–44.4 V), 750–5500 W | |
| Max RPM | 50,000 released @ 6.3 kgf (=61.78 N, VDE); 53,000 tested @ 7.0 kgf (=68.65 N) | |

**Discrepancy flagged, not resolved:** the 2012 PDF and the 2026 page disagree on weight
(122 vs 109 g) and housing length (58.5 vs 62 mm) — plausibly different revisions of the
same fan. Neither source has a thrust/current/RPM table; the PDF defers those to
ejets.at, which now redirects to tomjets.com with no tables.

## 3. HET 700-68 "Typhoon" — 39 mm stator, 5 mm shaft

Spec PDF: http://www.highendrc.com/member/31702/eshop/700-68motorspec.pdf ·
stator/shaft/poles from https://icare-icarus.3dcartstores.com/Typhoon-700-68-brushless-motor_p_1318.html

All rows: weight 330 g, length 67.5 mm, stator dia 39 mm, shaft 5 mm, **4 poles**,
for the 9305-700 fan unit, heatsink included, advance timing low (5–10°). The PDF gives
**no** stator dia, shaft dia or pole count — those are distributor data.

| Model | Kv | Rm (Ω) | Io | Cont. W | Max W | Max cells |
|---|---|---|---|---|---|---|
| 700-68-1125 | 1125 | 16.80 | 1.1 A @10 V | 1400 | 3000 | 14 |
| 700-68-1200 | 1200 | 16.80 | 1.3 A @12 V | 1400 | 3000 | 12 |
| 700-68-1400 | 1400 | 12.20 | 1.5 A @10 V | 1400 | 3000 | 10 |
| 700-68-1500 | 1500 | 9.90 | 1.5 A @10 V | 1400 | 3000 | 10 |
| 700-68-1680 | 1680 | 8.90 | 1.9 A @10 V | 1400 | 3000 | 8 |
| 700-68-2100 | 2100 | 5.80 | 2.5 A @10 V | 1400 | 2500 | 7 |
| 700-68-900 | 900 | 26.00 | 0.8 A @10 V | 1600 | 3500 | 18 |
| 700-68-750 | 750 | 36.00 | 0.7 A @12 V | 1800 | 3500 | 20 |

## 4. Independent bench data — HET 9305-700 90 mm fan (the key table)

Source: https://www.extremerc.com.au/estore/index.php?main_page=index&cPath=14_109
(Australian shop, own test stand, conditions stated per line). **Measured, not claimed.**

| Fan + motor | Pack | V | A | W in | rpm | Thrust | Thrust (N) |
|---|---|---|---|---|---|---|---|
| 9305-700 V1 + 700-68-1400Kv (350 g) | 8S 4000 | 30.06 | 61.3 | 1844 | 38,280 | | |
| 9305-700 V1 + 700-68-1400Kv | 10S 4000 | 36.35 | 82.4 | **3000** | 45,180 | 4.4+ kg | **43.15** |
| 9305-700 V2 + 700-68-1680Kv † | 6S 5000 | 22.36 | 47.6 | 1288 † | 34,140 | 2.4 kg | 23.54 |
| 9305-700 V2 + 700-68-1680Kv | 8S 4000 | 28.24 | 92.6 | **2616** | 42,360 | 4+ kg | **39.23** |
| 9305 + ARC3675-1 1680Kv (350 g) | 6S 4000 | 22.39 | 61 | 1366 | 34,440 | 2.4 kg | 23.54 |
| 9305 + ARC3675-1 1680Kv | 8S 4000 | 28.34 | 92 | 2607 | 43,880 | 4.0 kg | 39.23 |
| 9305 + ARC3655-1.5 1850Kv (241 g) | 6S 4000 | 22.38 | 65.8 | 1474 | 33,850 | 2.3 kg | 22.55 |
| 9305 + ARC3665-1 2080Kv (300 g) | 6S 4000 | 21.73 | 91 | 1980 | 39,660 | 3.0 kg | 29.42 |
| 9305 + HET 600-42 | 6S | 22.5 | 45.5 | 1023 | 31,700 | | |
| 9305 + HET 600-42 | 8S | 29.4 | 66.7 | 1960 | 39,200 | | |

† **Internal inconsistency in the source.** That row reads verbatim "22.36v / 47.6A / 1288W",
but 22.36 × 47.6 = 1064 W; matching 1288 W would need 57.6 A. The other nine rows reproduce
V × A to ≤ 0.2 %, so the odd one out is this row, not my transcription — treat its 1288 W
(or its 47.6 A) as unverified. The 6S thrust of 2.4 kg is unaffected.

Also: 700-68-1400Kv measured **1242 Kv under load** (vs 1400 nominal) at 10S;
700-68-1680Kv under load not given; ARC3675-1 measured 1538 Kv @6S / 1548 Kv @8S.

Schübeler line on the same site (https://www.extremerc.com.au/estore/index.php?main_page=index&cPath=14_181):
ARC 3675-1 motor, 8S 4000 30C: 29.75 V / 77.6 A / **2300 W** / 45,000 rpm — **no thrust stated**,
and it is the older **HDT** unit, not HST/DIA. So there is no measured thrust+power pair for
a 93 mm Schübeler anywhere I could fetch.

## 5. FDM filament datasheets

### (a) PLA — Prusament PLA High Speed (Prusa Polymers, TDS v1.0, 17-06-2026)
https://storage.googleapis.com/prusa3d-content-prod-14e8-wordpress-prusament-prod/2026/06/269cd3c8-prusament-pla-hs-technical-datasheet.pdf

| Property | Horizontal | Vertical xz | Method |
|---|---|---|---|
| Tensile Yield Strength | 68 ± 1 MPa | 65 ± 1 MPa | ISO 527-1 |
| Tensile Modulus | 2.5 ± 0.1 GPa | 2.3 ± 0.1 GPa | ISO 527-1 |
| Elongation at yield | 3.9 ± 0.1 % | 4.1 ± 0.2 % | ISO 527-1 |
| Flexural strength / modulus | 98 ± 1 MPa / 3.3 GPa | 95 ± 2 MPa / 2.8 GPa | ISO 178 |
| Charpy unnotched | 17 ± 1 kJ/m² | 19 ± 1 kJ/m² | ISO 179-1 |

Density 1.24 g/cm³ (ISO 1183) · HDT 57 °C @0.45 MPa · Shore D 85 · MFR 22–24 g/10 min.
**Filament (bulk) tensile yield 64 ± 1 MPa; Interlayer adhesion 41 ± 3 MPa;
"Tensile strength anisotropy coefficient 0.6"** — the TDS defines this verbatim as "the ratio
between tensile strength in the Z axis and in the XY axis. The higher the ratio (max. 1), the
more even the tensile strength in every direction." Nozzle 210 ± 20 °C, bed 50 ± 10 °C.
Test print: Prusa CORE One, 0.4 mm HF CHT nozzle, 0.20 mm layers, 2 perimeters, 100 %
rectilinear infill, 300 mm/s, nozzle 215 °C, bed 60 °C, extrusion multiplier 1.03.
Standard is **ISO 527, not ASTM D638** — do not label it ASTM.

### (b) PA-CF — Prusament PA11 Nylon Carbon Fiber (TDS v1.0, 29-06-2022)
https://prusament.com/wp-content/uploads/2022/08/TDS_PA11CFB.pdf

| Property | Horizontal | Vertical xz | Method |
|---|---|---|---|
| Tensile Yield Strength | 42 ± 1 MPa | 49 ± 2 MPa | ISO 527-1 |
| Tensile Modulus | 2.5 ± 0.1 GPa | 3.3 ± 0.1 GPa | ISO 527-1 |
| Elongation at yield | 3.3 ± 0.2 % | 2.6 ± 0.3 % | ISO 527-1 |
| Flexural strength / modulus | 63 ± 2 MPa / 3.0 GPa | 103 ± 3 MPa / 6.2 GPa | ISO 178 |
| Charpy unnotched | 30 ± 4 kJ/m² | 51 ± 4 kJ/m² | ISO 179-1 |
| Charpy notched | 12 ± 2 kJ/m² | 17 ± 1 kJ/m² | ISO 179-1 |

Density **1.11 g/cm³** (ISO 1183) · HDT 192 °C @0.45 MPa / 152 °C @1.80 MPa · Shore D 77 ·
moisture 0.20 %/24 h, 0.50 %/7 d. Filament tensile yield **61 ± 3 MPa**;
**Interlayer adhesion 20 ± 5 MPa** (method: "Prusa Polymers", not an ISO/ASTM standard).
Nozzle 285 ± 5 °C, bed 110 ± 10 °C, ≤100 mm/s, fan 20 %, hardened nozzle required.
Print: Prusa i3 MK3S/S+, Slic3r PE 2.4.2, 0.20 mm layers, 2 perimeters, 100 % rectilinear.
Product page (pros/cons) states "**Lower layer-to-layer adhesion (compared to pure PA)**":
https://prusament.com/materials/prusament-pa11-nylon-carbon-fiber/

Note the direction reversal vs PLA: for this PA-CF the **vertical xz column is higher** than
horizontal in strength, modulus and flexural values. Reported as printed; it is a real TDS
result, not a transcription slip. Do not assume PA-CF is the more anisotropic of the two on
the basis of reputation alone.

## 6. Z-direction (interlayer) strength of FDM parts

Manufacturer-anchored, above: PLA anisotropy coefficient **0.6**; PA11-CF interlayer
adhesion **20 MPa** vs filament **61 MPa** (= 0.33 of bulk). Printed XY for PA11-CF is only
42–49 MPa (= 0.69–0.80 of bulk), so its **Z/XY ≈ 20/42…20/49 = 0.41–0.48** — noticeably
worse than PLA's 0.6 even though PLA is the "weaker" material in bulk.

Independent, citable:
https://pmc.ncbi.nlm.nih.gov/articles/PMC9828590/ — Perez & Celik, *Investigation of
Interlayer Interface Strength and Print Morphology Effects in FDM 3D-Printed PLA*,
3D Printing and Additive Manufacturing 2021;8(1):23–32, doi:10.1089/3dp.2020.0109.
Specimens printed **upright so tension is normal to the interfaces**. Verbatim: "an average
2.4 GPa stiffness and an average 22.8 MPa tensile strength for printed specimens,
corresponding to a **32.4 % and 47.8 % reduction** from the bulk filament stiffness and
strength". FEM back-solve: interface strength 33.75 MPa (22.5 % below bulk). Eliminating
interlayer gaps would add 16.1 % stiffness and 19.8 % strength, but printed strength is
still capped at **62.5 % of filament strength**.
Derived (not printed on the page): Z/XY tensile ≈ 22.8 / 43.7 ≈ **0.52**; stiffness ≈ 0.68.

Corroborating mechanism (carbon-fibre PA, open access):
https://pmc.ncbi.nlm.nih.gov/articles/PMC11084894/ — "the transverse mechanical properties
appear to be mainly governed by the quality of the adhesion between adjacent intra or
inter-layer beads"; UD-90° tests characterise bond quality, not fibre. Same paper: 0°/90°
failure sections had effective resistant area "even 65 % of the nominal ones", so
nominal-area strengths (25.6 MPa for N090, 24.3 MPa for W090; ±45° gave 31.3 / 29.2 MPa)
understate true local stress.

## GAPS

1. **No independent measured thrust AND input power for any 93 mm unit.** Schübeler HST
   publishes only ranges; the one Schübeler bench line on Extreme RC is the older 54 mm-class
   HDT with no thrust.
2. **No per-point current figure for DS-51-DIA HST** — its two performance charts are images.
3. **DS-51-AXI HDS blade count not stated** on the product page; site began refusing
   connections during this session, so it could not be re-checked.
4. **Jetfan 90 v2 has no thrust/current/RPM table** in the datasheet; the promised 5S–12S
   tables are gone (ejets.at now redirects to tomjets.com).
5. **No bench watts for a 90–93 mm unit at 12S.** Highest verified points stop at 10S
   (3000 W, 43.15 N measured) and 8S (~2616 W, 39.23 N measured).
6. **HET 700-68 has no measured efficiency, no pole-pair-corrected Kv table, and the PDF
   omits stator/shaft/poles** — those come from a distributor page, not HET.
7. **No PA6-CF datasheet obtained.** Polymaker, 3DXTech, eSUN and Fiberlogy all returned
   403/404; only a PA11-CF TDS was readable. If a PA6-CF specifically is required, that is
   still missing.
8. **No manufacturer Z-knockdown figure for any carbon-fibre nylon** — Prusa gives interlayer
   adhesion in MPa but no XY-normalised coefficient for PA11-CF (only for PLA, 0.6).
9. **Nothing here is at your 94 mm bore / 90–93 mm rotor / 133.3 m/s / 49.55 N design point.**
   The measured 43.15 N @ 3000 W is a *static* bench number at 10S; installed thrust at
   133.3 m/s will be lower and no source gives installed (in-duct, forward-speed) data.
10. **One ExtremeRC row fails its own arithmetic** (V2/6S: 22.36 V × 47.6 A = 1064 W, not the
    stated 1288 W). Nine other rows agree to ≤0.2 %. That single watt figure is unusable;
   the 6S thrust of 2.4 kg from the same row is still usable.