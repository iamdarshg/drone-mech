"""stl_io.py - shared STL read / write / census helpers.

Extracted from m2_geo.py because m2_geo has no __main__ guard: importing it re-ran the
whole stage-2 body and silently rewrote blade.stl with the OLD buggy 9-section loft,
undoing the blade rebuild.  Geometry scripts that only need I/O import this instead.
"""
import os
import numpy as np

def write_stl(path, tris):
    tris = np.asarray(tris, dtype=np.float64)
    keep = ((np.abs(tris[:,0]-tris[:,1]).sum(1) > 1e-12) &
            (np.abs(tris[:,1]-tris[:,2]).sum(1) > 1e-12) &
            (np.abs(tris[:,2]-tris[:,0]).sum(1) > 1e-12))
    tris = tris[keep]
    vol0 = np.sum(np.einsum("ij,ij->i", tris[:,0], np.cross(tris[:,1], tris[:,2])))
    if vol0 < 0: tris = tris[:, ::-1]
    v = tris.reshape(-1, 3)
    n = np.cross(v[1::3] - v[0::3], v[2::3] - v[0::3])
    ln = np.linalg.norm(n, axis=1); ln[ln == 0] = 1.0
    n = n / ln[:, None]
    rec = np.zeros(len(tris), dtype=[('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')])
    rec['n'] = n; rec['v'] = tris
    with open(path, 'wb') as f:
        f.write(b'\0' * 80); f.write(np.uint32(len(tris)).tobytes()); f.write(rec.tobytes())

def read_stl(path):
    with open(path, 'rb') as f:
        f.read(80); n = int(np.frombuffer(f.read(4), '<u4')[0])
        rec = np.frombuffer(f.read(50 * n), dtype=[('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')])
    return rec['v'].astype(np.float64)

def census(path):
    tris = read_stl(path)
    v = tris.reshape(-1, 3)
    key = np.round(v, 6)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    f = inv.reshape(-1, 3)
    e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    e_sorted = np.sort(e, axis=1)
    _, cnt = np.unique(e_sorted, axis=0, return_counts=True)
    vol = float(np.sum(np.einsum('ij,ij->i', tris[:, 0],
                  np.cross(tris[:, 1], tris[:, 2]))) / 6.0)
    # bodies = connected components over shared vertices
    parent = np.arange(len(np.unique(inv)))
    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a
    for a, b in e_sorted:
        ra, rb = find(a), find(b)
        if ra != rb: parent[ra] = rb
    bodies = len({find(i) for i in range(len(parent))})
    return dict(file=os.path.basename(path), tris=int(len(tris)),
                bodies=int(bodies), boundary_edges=int(np.sum(cnt == 1)),
                nonmanifold_edges=int(np.sum(cnt > 2)), volume_cm3=round(abs(vol) * 1e6, 3),
                positive_volume=bool(vol > 0))

