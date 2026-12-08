"""Re-colour frame_sz.ply (written by fea_levitas.py with a +-3.5 MPa blue-grey-red map) with a
stronger palette and a +-2.5 MPa range, without re-running the solver."""
import numpy as np

SRC = r"C:/Programming/hakaton/zeroG/_work/fea/frame_sz.ply"
DST = r"C:/Programming/hakaton/zeroG/_work/fea/frame_sz_vis.ply"
S_OLD, S_NEW = 3.5, 2.5
LO0, MID0, HI0 = np.array([0.17, 0.32, 0.80]), np.array([0.86, 0.86, 0.86]), np.array([0.78, 0.07, 0.10])
LO1, MID1, HI1 = np.array([0.08, 0.22, 0.85]), np.array([0.60, 0.61, 0.63]), np.array([0.88, 0.08, 0.08])

lines = open(SRC).read().split("\n")
h = lines.index("end_header")
nv = int([l for l in lines[:h] if l.startswith("element vertex")][0].split()[-1])
V = np.array([l.split() for l in lines[h + 1:h + 1 + nv]], dtype=float)
rgb = V[:, 3:6] / 255.0
lower = rgb[:, 2] >= rgb[:, 0]
s = np.where(lower,
             (rgb[:, 0] - LO0[0]) / (MID0[0] - LO0[0]) - 1.0,          # -1 .. 0
             (MID0[2] - rgb[:, 2]) / (MID0[2] - HI0[2]))                # 0 .. 1
sz = np.clip(s, -1, 1) * S_OLD
x = np.clip(sz / S_NEW, -1, 1)[:, None]
col = np.where(x < 0, MID1 + (LO1 - MID1) * (-x), MID1 + (HI1 - MID1) * x)
col = (np.clip(col, 0, 1) * 255).round().astype(int)
out = lines[:h + 1]
for p, c in zip(V[:, :3], col):
    out.append("%.5f %.5f %.5f %d %d %d" % (p[0], p[1], p[2], c[0], c[1], c[2]))
out += lines[h + 1 + nv:]
open(DST, "w").write("\n".join(out))
print("recovered sz range %.2f .. %.2f MPa, wrote %s" % (sz.min(), sz.max(), DST))
