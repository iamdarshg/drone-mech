# Round 60c — what the active pack cooling actually costs

Round 60b sized the *requirement*: holding 2.7 kW/motor continuously needs
`r_pack <= 0.0143 K/W` (q_pack = 2456 W at 8.1 Ah, pack <= 60 °C, ambient 25 °C).
This note sizes the *hardware* and checks the link that decides it: the heat has
to leave the aircraft. Owner answer: **2.7 kW continuous is a liquid-loop problem,
and air-side rejection — not the cold plate — is the binding constraint.**

## The chain (each link is in `round60_cold_plate.py`)

| link | number | note |
|---|---|---|
| pack limit | 60 °C | cells |
| pack → coolant | 10 K (coolant mean 50 °C) | 4 K plate + 6 K cell→plate/spreader |
| cold plate | R = 0.00163 K/W, channel area **0.205 m²** at h 3000 W/m²K | small |
| loop | **3.53 L/min** for a 10 K rise; pump **5.0 W** | 30 kPa loop ΔP, 35 % pump efficiency |
| coolant → air | 17.5 K (coolant 50 °C vs 32.52 °C ram air) | dT shrinks on hot days |
| air-side h | **281 W/m²K** (Reynolds analogy on the drag-basis Cf 0.002728); 298 flat-plate | tied to the drag number the project trusts |
| **air-side area** | **0.50 m²** = **54 % of the 0.92 m² wetted airframe** | a ~0.05 m² core at 10 m²/m² fin density |
| mass | **+1.17 kg** (plate 0.35 + coolant 0.25 + skin exchanger 0.45 + pump 0.12) | AUW 7.57 → 8.74 kg |
| T/W | power_closure **2.35**, actuator-disk **1.77** | R-04 needs ≥ 2.0 — the conservative basis fails |

## Why an external radiator is not an option

At 480 km/h the dynamic pressure is 16.5 kPa. A separate finned block faces the
164 m/s stream:

| face area | drag at Cd 1.0 | vs 56.3 N drag budget |
|---|---|---|
| 0.01 m² | 109 N | 1.9× |
| 0.02 m² | 218 N | 3.9× |
| 0.05 m² | 544 N | 9.7× |

So the only viable route is a **flush skin exchanger** (using airframe surface as
the heat-exchange area), or a **bigger pack** to cut q_pack. A flush exchanger's
own pressure drag and interference are not modelled here — they would make C1
worse, not better.

## The other lever: a bigger pack

q_pack = i²R falls as capacity rises, and the rejection area falls with it:

| pack | mass | q_pack | air area | % of wetted |
|---|---|---|---|---|
| 8.1 Ah | 2.48 kg | 2456 W | 0.50 m² | 54 % |
| 9.16 Ah | 2.81 kg | 2172 W | 0.44 m² | 48 % |
| 12 Ah | 3.67 kg | 1688 W | 0.34 m² | 37 % |
| 16.2 Ah | 4.96 kg | 1308 W | 0.27 m² | 29 % |
| 24 Ah | 7.35 kg | 966 W | 0.20 m² | 21 % |

A 16.2 Ah pack cuts the rejection area to 29 % of wetted for +2.16 kg of pack;
it is the cheaper lever on the air side, but it trades mass and (statically)
T/W the other way.

## Sensitivity

| case | dT | area | % of wetted |
|---|---|---|---|
| h 200 W/m²K (conservative) | 17.5 K | 0.70 m² | 76 % |
| h 281 W/m²K (design) | 17.5 K | 0.50 m² | 54 % |
| h 400 W/m²K (optimistic) | 17.5 K | 0.35 m² | 38 % |
| 40 °C day (ram air +10 K) | 7.5 K | 1.17 m² | 127 % |

On a 40 °C day the coolant is still capped at 50 °C, so the air-side ΔT shrinks
to 7.5 K and the required area exceeds the entire wetted airframe. **2.7 kW
continuous is a cold-day / 480 km/h-only rating** on this pack.

## Limits

- Air-side h is a Reynolds analogy on the drag-basis Cf — order of magnitude.
- Fin area density 10 m²/m², loop ΔP 30 kPa, pump efficiency 0.35 and the mass
  items are design targets, not measured.
- Flush skin exchanger pressure drag / interference with the 56.3 N drag budget
  is not modelled.
- Pack footprint is not modelled; channel area is derived from the dT budget.
- R-04 T/W uses the round-60 static bases; the actuator-disk bound (1.77) is the
  conservative one, power_closure (2.35) stays above 2.0.

## Reproduce

```bash
cd edf2/code
python round60_cold_plate.py && python test_round60_cold_plate.py
```
