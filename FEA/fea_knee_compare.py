"""Rev A (sharp knee) vs Rev B (r8 KneeFillet): von Mises, principal stresses and the stress across the layers (sz)
at the knee, hub seat and post root, read from the two CalculiX runs (frame.inp + frame.frd)."""
import numpy as np, math, sys, json


def load(wd):
    xyz = {}
    with open(wd + "/frame.inp") as f:
        on = False
        for line in f:
            if line.startswith("*"):
                on = line.upper().startswith("*NODE") and "PRINT" not in line.upper() and "FILE" not in line.upper()
                continue
            if on:
                p = line.split(",")
                if len(p) >= 4:
                    xyz[int(p[0])] = (float(p[1]), float(p[2]), float(p[3]))
    n = max(xyz)
    X = np.zeros((n, 3))
    for k, v in xyz.items():
        X[k - 1] = v
    S = np.zeros((n, 6))
    cur = None
    with open(wd + "/frame.frd") as f:
        for line in f:
            if line.startswith(" -4"):
                cur = "S" if line[3:].split()[0] == "STRESS" else None
                continue
            if cur and line.startswith(" -1"):
                S[int(line[3:13]) - 1] = [float(line[13 + 12 * k:25 + 12 * k]) for k in range(6)]
            elif line.startswith(" -3"):
                cur = None
    return X, S


def vmis(S):
    sx, sy, sz, txy, tyz, tzx = S.T
    return np.sqrt(0.5 * ((sx - sy) ** 2 + (sy - sz) ** 2 + (sz - sx) ** 2) + 3 * (txy ** 2 + tyz ** 2 + tzx ** 2))


c, s = math.cos(math.radians(30)), math.sin(math.radians(30))
out = {}
for tag, wd in (("A", "C:/Programming/hakaton/zeroG/_work/fea_revA"), ("B", "C:/Programming/hakaton/zeroG/_work/fea")):
    X, S = load(wd)
    vm = vmis(S)
    u = X[:, 0] * c + X[:, 1] * s
    t = -X[:, 0] * s + X[:, 1] * c
    z = X[:, 2]
    knee = (u > 30) & (u < 46) & (np.abs(t) < 8.6) & (z > 28) & (z < 44)
    hub = (np.hypot(X[:, 0], X[:, 1]) < 15) & (z > 70)
    root = (u > 35) & (u < 51) & (np.abs(t) < 8.6) & (z < 14)
    r = {}
    for nm, m in (("knee", knee), ("hub", hub), ("root", root)):
        i = np.where(m)[0][np.argmax(vm[m])]
        T = np.array([[S[i, 0], S[i, 3], S[i, 5]], [S[i, 3], S[i, 1], S[i, 4]], [S[i, 5], S[i, 4], S[i, 2]]])
        w, v = np.linalg.eigh(T)
        k = np.argmax(np.abs(w))
        r[nm] = dict(vm=round(float(vm[i]), 2), at_u_t_z=[round(float(u[i]), 1), round(float(t[i]), 1), round(float(z[i]), 1)],
                     principal=[round(float(x), 2) for x in w], dominant_dir_z=round(float(abs(v[2, k])), 2),
                     sz_min=round(float(S[m, 2].min()), 2), sz_max=round(float(S[m, 2].max()), 2))
    out[tag] = r
    print(tag, json.dumps(r))
json.dump(out, open("C:/Programming/hakaton/zeroG/_work/fea/knee_compare.json", "w"), indent=1)
