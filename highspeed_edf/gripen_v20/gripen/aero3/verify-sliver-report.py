"""Verify the load-bearing claim: are the six sub-10-um-edge cells EXACTLY the six at the cluster?

REPORT_SLIVER_SINGULARITY.md says:

    "exactly six cells in the entire mesh have an edge below 10 um - these six,
     and nobody else"

That was assembled from two separate printouts (a count of 6, and a table of 6
listed cells). A count matching a list is not a proof that the two sets are the
same set - that is precisely the "subset count == total" trap that has produced a
false PASS in this programme before. This checks set equality explicitly and
exits non-zero if it fails.

Also re-checks the numbers quoted in the report so a later reader does not have to
trust the transcript.
"""
import gmsh
import numpy as np

MSH = r"D:\ep-audit-evidence\gripen\aero3\gripen_aero_volume.msh"
CLUSTER = np.array([-0.1338, -0.0398, 0.1156])
REPORTED = {105586, 84486, 214834, 214836, 214840, 214838}

gmsh.initialize()
gmsh.option.setNumber("General.Terminal", 0)
gmsh.open(MSH)

ntags, ncoords, _ = gmsh.model.mesh.getNodes()
xyz = ncoords.reshape(-1, 3)
tag2idx = {int(t): i for i, t in enumerate(ntags)}

types, _, nodes = gmsh.model.mesh.getElements(3)
tets = None
for et, ns in zip(types, nodes):
    if et == 4:
        tets = ns.reshape(-1, 4).astype(np.int64)
        break
vidx = np.array([tag2idx[int(t)] for t in tets.ravel()], dtype=np.int64).reshape(-1, 4)
p = xyz[vidx]

a, b, c, d = p[:, 0], p[:, 1], p[:, 2], p[:, 3]
vol = np.abs(np.einsum("ij,ij->i", b - a, np.cross(c - a, d - a))) / 6.0
cent = p.mean(axis=1)

EDGES = [(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)]
E = np.stack([np.linalg.norm(p[:, i] - p[:, j], axis=1) for i, j in EDGES], axis=1)
shortest = E.min(axis=1)

print(f"cells: {len(tets)}")

# --- the claim, as a set comparison ---
sub10 = set(int(i) for i in np.where(shortest < 10e-6)[0])
print(f"\ncells with shortest edge < 10 um: {len(sub10)}  -> {sorted(sub10)}")
print(f"cells the report named          : {len(REPORTED)}  -> {sorted(REPORTED)}")

same = sub10 == REPORTED
print(f"SETS IDENTICAL: {same}")
if not same:
    print(f"  only in computed : {sorted(sub10 - REPORTED)}")
    print(f"  only in report   : {sorted(REPORTED - sub10)}")

# --- re-verify every number the report quotes ---
print("\nre-checking the report's numbers:")
checks = []


def chk(label, got, want, tol=0.0):
    ok = abs(got - want) <= tol * abs(want) if tol else got == want
    checks.append((label, ok, got, want))
    print(f"  [{'OK ' if ok else 'BAD'}] {label}: got {got!r}, report says {want!r}")


chk("cells with shortest edge < 10 um", len(sub10), 6)
chk("cells with shortest edge < 1 um", int((shortest < 1e-6).sum()), 0)
chk("global min shortest edge (mm)", round(float(shortest.min()) * 1e3, 6), 0.003199)
chk("shortest-edge p01 (mm)", round(float(np.percentile(shortest, 1)) * 1e3, 6), 0.725583)
chk("shortest-edge p50 (mm)", round(float(np.percentile(shortest, 50)) * 1e3, 6), 1.885620)
chk("min cell volume", float(f"{vol.min():.4e}"), 7.8965e-15, 1e-4)
chk("total volume", round(float(vol.sum()), 5), 187.92394)

# the six slivers' volumes and distances to the cluster
print("\n  per-sliver re-check (volume, distance to cluster):")
for i in sorted(REPORTED):
    dist = float(np.linalg.norm(cent[i] - CLUSTER) * 1000)
    print(f"    cell {i}: vol {vol[i]:.4e} m3, {dist:.3f} mm, "
          f"minEdge {shortest[i]*1e3:.4f} mm")

# did all six really have the same shortest edge?
edges6 = [round(float(shortest[i]) * 1e6, 1) for i in sorted(REPORTED)]
print(f"\n  shortest edge of the six (um): {edges6}")
identical = len(set(edges6)) == 1
checks.append(("all six share one shortest edge", identical, edges6, "one value"))
print(f"  [{'OK ' if identical else 'BAD'}] all six identical: {identical}")

gmsh.finalize()

bad = [c for c in checks if not c[1]]
print(f"\n=== {len(checks) - len(bad)}/{len(checks)} checks pass ===")
if bad or not same:
    print("REPORT HAS AT LEAST ONE FALSE CLAIM")
    raise SystemExit(1)
print("report is faithful to the mesh")
raise SystemExit(0)
