# Linear-elastic FEA of the LEVITAS parts with Gmsh (quadratic tets) + CalculiX.
#   case "spring": quarter model of the bellows SpringLink (symmetry x=0, z=3),
#                  displacement-controlled stretch -> stiffness k and stress at preload
#   case "frame" : Frame (as base) under the rated 2 kg load:
#                  hanger head pushes the hub-pocket floor down with T = W + 3 x 3.9 N = 31.3 N,
#                  three spring heads pull the seat ceilings up with 3.9 N each, bed face fixed
# Writes results JSON plus stress-coloured surface meshes (PLY) for rendering.
# usage: freecadcmd -c "exec(open(r'.../fea_levitas.py').read())"   (env FEA_CASES=spring,frame)
import os, sys, json, math, subprocess, time
import numpy as np
import FreeCAD as App
import Part

ROOT = r"C:/Programming/hakaton/zeroG"
FC = os.environ.get("FEA_FC", os.path.join(ROOT, "submission", "CAD", "Levitas.FCStd"))
WD = os.environ.get("FEA_WD", os.path.join(ROOT, "_work", "fea"))
BIN = os.path.join(os.environ["LOCALAPPDATA"], "Programs", "FreeCAD 26.3", "bin")
GMSH, CCX = os.path.join(BIN, "gmsh.exe"), os.path.join(BIN, "ccx.exe")
os.makedirs(WD, exist_ok=True)
OMP = os.path.join(ROOT, "_work", "fea", "omp")   # holds libomp140.x86_64.dll (copy of FreeCAD's LLVM libomp) needed by gmsh
ENV = dict(os.environ, PATH=OMP + os.pathsep + BIN + os.pathsep + os.environ.get("PATH", ""))

E_MOD, NU = 1800.0, 0.38          # printed PETG, MPa
CASES = os.environ.get("FEA_CASES", "spring,frame").split(",")
TOL = 1e-3


def log(*a):
    print(*a)
    sys.stdout.flush()


# ------------------------------------------------------------------ mesh I/O
def mesh_step(step, h, name):
    msh = os.path.join(WD, name + ".msh")
    cmd = [GMSH, step, "-3", "-order", "2", "-clmax", str(h), "-clmin", str(h * 0.35),
           "-setnumber", "Mesh.SecondOrderLinear", "1", "-setnumber", "Mesh.Algorithm3D", "1", "-setnumber", "Mesh.Algorithm", "6",
           "-format", "msh2", "-o", msh, "-nt", "8"]
    t = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True, env=ENV, cwd=BIN)
    if r.returncode != 0 or not os.path.exists(msh):
        log(r.stdout[-2000:], r.stderr[-2000:])
        raise RuntimeError("gmsh failed")
    log("  gmsh %.1fs" % (time.time() - t))
    return msh


def read_msh2(path):
    with open(path) as f:
        L = f.read().split("\n")
    i = L.index("$Nodes")
    n = int(L[i + 1])
    raw = np.array([list(map(float, s.split())) for s in L[i + 2:i + 2 + n]])
    ids = raw[:, 0].astype(int)
    xyz = raw[:, 1:4]
    j = L.index("$Elements")
    m = int(L[j + 1])
    tets = []
    for s in L[j + 2:j + 2 + m]:
        p = s.split()
        if p[1] == "11":
            nt = int(p[2])
            tets.append(list(map(int, p[3 + nt:3 + nt + 10])))
    tets = np.array(tets, dtype=int)
    # gmsh tet10 -> CalculiX C3D10: swap midside nodes 8 and 9
    tets = tets[:, [0, 1, 2, 3, 4, 5, 6, 7, 9, 8]]
    # compact node numbering
    remap = np.full(ids.max() + 1, -1, dtype=int)
    remap[ids] = np.arange(len(ids))
    tets = remap[tets]
    used = np.unique(tets)
    keep = np.full(len(ids), -1, dtype=int)
    keep[used] = np.arange(len(used))
    xyz = xyz[used]
    tets = keep[tets]
    # orientation: positive volume
    a, b, c, d = (xyz[tets[:, k]] for k in range(4))
    vol = np.einsum("ij,ij->i", np.cross(b - a, c - a), d - a)
    neg = vol < 0
    if neg.any():
        tets[neg] = tets[neg][:, [0, 2, 1, 3, 6, 5, 4, 7, 9, 8]]
    # sanity: midside node 8 must be the midpoint of corners 1 and 3
    err = np.abs(xyz[tets[:, 8]] - 0.5 * (xyz[tets[:, 1]] + xyz[tets[:, 3]])).max()
    log("  nodes %d, tets %d, flipped %d, midside check %.2e" % (len(xyz), len(tets), neg.sum(), err))
    if err > 1e-6:
        raise RuntimeError("tet10 node ordering mismatch")
    return xyz, tets


def write_inp(path, xyz, tets, nsets, boundary, cloads, prints):
    with open(path, "w") as f:
        f.write("*HEADING\nLEVITAS FEA\n*NODE, NSET=NALL\n")
        for i, (x, y, z) in enumerate(xyz):
            f.write("%d, %.6f, %.6f, %.6f\n" % (i + 1, x, y, z))
        f.write("*ELEMENT, TYPE=C3D10, ELSET=EALL\n")
        for i, t in enumerate(tets):
            f.write("%d, %s\n" % (i + 1, ", ".join(str(v + 1) for v in t)))
        for nm, ids in nsets.items():
            f.write("*NSET, NSET=%s\n" % nm)
            ids = list(ids)
            for k in range(0, len(ids), 12):
                f.write(", ".join(str(v + 1) for v in ids[k:k + 12]) + "\n")
        f.write("*MATERIAL, NAME=PETG\n*ELASTIC\n%.1f, %.3f\n" % (E_MOD, NU))
        f.write("*SOLID SECTION, ELSET=EALL, MATERIAL=PETG\n")
        f.write("*STEP\n*STATIC\n*BOUNDARY\n")
        for line in boundary:
            f.write(line + "\n")
        if cloads:
            f.write("*CLOAD\n")
            for nid, dof, val in cloads:
                f.write("%d, %d, %.8e\n" % (nid + 1, dof, val))
        f.write("*NODE FILE\nU\n*EL FILE\nS\n")
        for nset in prints:
            f.write("*NODE PRINT, NSET=%s, TOTALS=ONLY\nRF\n" % nset)
        f.write("*END STEP\n")


def run_ccx(job):
    env = dict(ENV, OMP_NUM_THREADS="8", CCX_NPROC_EQUATION_SOLVER="8")
    t = time.time()
    r = subprocess.run([CCX, "-i", job], cwd=WD, capture_output=True, text=True, env=env)
    log("  ccx %.1fs rc=%d" % (time.time() - t, r.returncode))
    if r.returncode != 0 or "*ERROR" in r.stdout:
        log(r.stdout[-3000:])
        raise RuntimeError("ccx failed")


def read_frd(path, n):
    U = np.zeros((n, 3))
    S = np.zeros((n, 6))
    cur = None
    with open(path) as f:
        for line in f:
            if line.startswith(" -4"):
                key = line[3:].split()[0]
                cur = U if key == "DISP" else (S if key == "STRESS" else None)
                continue
            if cur is not None and line.startswith(" -1"):
                nid = int(line[3:13]) - 1
                ncomp = cur.shape[1]
                vals = [float(line[13 + 12 * k:25 + 12 * k]) for k in range(ncomp)]
                cur[nid] = vals
            elif line.startswith(" -3"):
                cur = None
    return U, S


def read_totals(path):
    """sums of RF printed with TOTALS=ONLY, in order of appearance"""
    out = []
    with open(path) as f:
        L = f.read().split("\n")
    for i, s in enumerate(L):
        if s.strip().startswith("total force"):
            for t in L[i + 1:i + 4]:
                p = t.split()
                if len(p) >= 3:
                    out.append([float(v) for v in p[-3:]])
                    break
    return out


def von_mises(S):
    sx, sy, sz, txy, tyz, tzx = S.T
    return np.sqrt(0.5 * ((sx - sy) ** 2 + (sy - sz) ** 2 + (sz - sx) ** 2) + 3 * (txy ** 2 + tyz ** 2 + tzx ** 2))


# ------------------------------------------------------------------ surface + colours
FACES = [((0, 1, 2), (4, 5, 6)), ((0, 1, 3), (4, 8, 7)), ((1, 2, 3), (5, 9, 8)), ((0, 2, 3), (6, 9, 7))]


def boundary_faces(xyz, tets):
    allf = []
    for ci, mi in FACES:
        allf.append(np.hstack([tets[:, list(ci)], tets[:, list(mi)], np.arange(len(tets))[:, None]]))
    allf = np.vstack(allf)
    key = np.sort(allf[:, :3], axis=1)
    _, idx, cnt = np.unique(key, axis=0, return_index=True, return_counts=True)
    bf = allf[idx[cnt == 1]]
    # orient outward
    cen_t = xyz[tets[bf[:, 6], :4]].mean(axis=1)
    a, b, c = xyz[bf[:, 0]], xyz[bf[:, 1]], xyz[bf[:, 2]]
    nrm = np.cross(b - a, c - a)
    inward = np.einsum("ij,ij->i", nrm, (a + b + c) / 3 - cen_t) < 0
    bf[inward] = bf[inward][:, [0, 2, 1, 5, 4, 3, 6]]   # swap corners 1,2 and mids (01<->20)
    return bf


def turbo(x):
    x = np.clip(x, 0, 1)
    r = 0.13572138 + x * (4.61539260 + x * (-42.66032258 + x * (132.13108234 + x * (-152.94239396 + x * 59.28637943))))
    g = 0.09140261 + x * (2.19418839 + x * (4.84296658 + x * (-14.18503333 + x * (4.27729857 + x * 2.82956604))))
    b = 0.10667330 + x * (12.64194608 + x * (-60.58204836 + x * (110.36276771 + x * (-89.90310912 + x * 27.34824973))))
    return np.clip(np.stack([r, g, b], 1), 0, 1)


def diverging(x):
    """blue (compression) - light grey - red (tension), x in [0, 1], 0.5 = zero stress"""
    x = np.clip(x, 0, 1)[:, None]
    lo, mid, hi = np.array([0.17, 0.32, 0.80]), np.array([0.86, 0.86, 0.86]), np.array([0.78, 0.07, 0.10])
    a = np.clip(2 * x, 0, 1)
    b = np.clip(2 * x - 1, 0, 1)
    return np.where(x < 0.5, lo + (mid - lo) * a, mid + (hi - mid) * b)


def write_ply(path, xyz, bf, scalar, vmax, signed=False):
    used = np.unique(bf[:, :6])
    m = np.full(len(xyz), -1, dtype=int)
    m[used] = np.arange(len(used))
    if signed:
        col = (diverging(0.5 + 0.5 * scalar[used] / vmax) * 255).round().astype(int)
    else:
        col = (turbo(scalar[used] / vmax) * 255).round().astype(int)
    tris = []
    for c0, c1, c2, m01, m12, m20, _ in bf:
        tris += [(c0, m01, m20), (m01, c1, m12), (m20, m12, c2), (m01, m12, m20)]
    tris = m[np.array(tris)]
    with open(path, "w") as f:
        f.write("ply\nformat ascii 1.0\nelement vertex %d\nproperty float x\nproperty float y\nproperty float z\n"
                "property uchar red\nproperty uchar green\nproperty uchar blue\nelement face %d\n"
                "property list uchar int vertex_indices\nend_header\n" % (len(used), len(tris)))
        P = xyz[used]
        for (x, y, z), (r, g, b) in zip(P, col):
            f.write("%.5f %.5f %.5f %d %d %d\n" % (x, y, z, r, g, b))
        for a, b, c in tris:
            f.write("3 %d %d %d\n" % (a, b, c))
    log("  wrote", os.path.basename(path), len(used), "verts", len(tris), "tris")


# ------------------------------------------------------------------ geometry
doc = App.openDocument(FC)


def obj(label):
    o = doc.getObject(label)
    if o is None:
        o = doc.getObjectsByLabel(label)[0]
    return o


results = {}
if os.path.exists(os.path.join(WD, "fea_results.json")):
    results = json.load(open(os.path.join(WD, "fea_results.json")))

# ====================================================================== SPRING
if "spring" in CASES:
    log("== spring (quarter model)")
    sp = obj("SpringLink").Shape.copy()
    bb = sp.BoundBox
    log("  bbox", [round(v, 3) for v in (bb.XMin, bb.XMax, bb.YMin, bb.YMax, bb.ZMin, bb.ZMax)])
    zc = 0.5 * (bb.ZMin + bb.ZMax)
    q = sp.common(Part.makeBox(bb.XMax + 5, bb.YLength + 10, bb.ZMax - zc + 5, App.Vector(0, bb.YMin - 5, zc)))
    step = os.path.join(WD, "spring_quarter.step")
    q.exportStep(step)
    xyz, tets = read_msh2(mesh_step(step, float(os.environ.get("FEA_H_SPRING", "0.75")), "spring"))
    x, y, z = xyz.T
    y_lo, y_hi = bb.YMin + 3.0, bb.YMax - 3.0          # inner (bearing) faces of the two T-heads
    head = (x >= 3.0 - TOL) & (x <= 7.0 + TOL)
    FIX = np.where(head & (np.abs(y - y_lo) < TOL))[0]
    PULL = np.where(head & (np.abs(y - y_hi) < TOL))[0]
    SYMX = np.where(np.abs(x) < TOL)[0]
    SYMZ = np.where(np.abs(z - zc) < TOL)[0]
    log("  sets FIX %d PULL %d SYMX %d SYMZ %d" % (len(FIX), len(PULL), len(SYMX), len(SYMZ)))
    STRETCH = 2.5                                       # installed preload stretch, mm
    bnd = ["FIX, 2, 2, 0.", "PULL, 2, 2, %.4f" % STRETCH, "SYMX, 1, 1, 0.", "SYMZ, 3, 3, 0."]
    job = "spring"
    write_inp(os.path.join(WD, job + ".inp"), xyz, tets,
              dict(FIX=FIX, PULL=PULL, SYMX=SYMX, SYMZ=SYMZ), bnd, [], ["PULL"])
    run_ccx(job)
    U, S = read_frd(os.path.join(WD, job + ".frd"), len(xyz))
    tot = read_totals(os.path.join(WD, job + ".dat"))
    F_q = abs(tot[0][1]) if tot else float("nan")
    F = 4 * F_q
    k = F / STRETCH
    vm = von_mises(S)
    i_max = int(np.argmax(vm))
    r = dict(E_MPa=E_MOD, nu=NU, nodes=int(len(xyz)), tets=int(len(tets)), stretch_mm=STRETCH,
             force_N=round(F, 3), k_N_per_mm=round(k, 3), vm_max_MPa=round(float(vm.max()), 2),
             vm_p99_MPa=round(float(np.percentile(vm, 99.5)), 2),
             vm_max_at=[round(float(v), 2) for v in xyz[i_max]],
             vm_at_7mm_MPa=round(float(vm.max()) * 7.0 / STRETCH, 1), force_at_7mm_N=round(k * 7.0, 2))
    log("  RESULT", r)
    results["spring"] = r
    # full spring surface for rendering: mirror the quarter in x and z
    bf = boundary_faces(xyz, tets)
    def mirrored(P, mx, mz):
        Q = P.copy()
        if mx: Q[:, 0] = -Q[:, 0]
        if mz: Q[:, 2] = 2 * zc - Q[:, 2]
        return Q
    D = xyz + U                                          # true-scale deformed shape
    vmax = float(np.percentile(vm, 99.7))
    parts = []
    for mx in (0, 1):
        for mz in (0, 1):
            Pm = mirrored(D, mx, mz)
            b2 = bf.copy()
            if mx ^ mz:
                b2 = b2[:, [0, 2, 1, 5, 4, 3, 6]]
            parts.append((Pm, b2))
    # merge four copies (duplicate vertices on symmetry planes are harmless for rendering)
    allP, allF, allS = [], [], []
    off = 0
    for Pm, b2 in parts:
        allP.append(Pm)
        f2 = b2.copy()
        f2[:, :6] += off
        allF.append(f2)
        allS.append(vm)
        off += len(Pm)
    write_ply(os.path.join(WD, "spring_vm.ply"), np.vstack(allP), np.vstack(allF), np.concatenate(allS), vmax)
    results["spring"]["color_max_MPa"] = round(vmax, 2)
    json.dump(results, open(os.path.join(WD, "fea_results.json"), "w"), indent=1)

# ====================================================================== FRAME
if "frame" in CASES:
    log("== frame (base, rated load)")
    fr = None
    for lab in ("RimFillet", "BedChamfer"):   # 0.5 mm bed chamfer and logo are structurally irrelevant
        try:
            fr = obj(lab).Shape.copy()
            log("  using feature", lab)
            break
        except Exception:
            continue
    step = os.path.join(WD, "frame.step")
    fr.exportStep(step)
    xyz, tets = read_msh2(mesh_step(step, float(os.environ.get("FEA_H_FRAME", "2.0")), "frame"))
    x, y, z = xyz.T
    zb = 77.0                                            # hanger bearing face (pocket floor)
    W = 2.0 * 9.81
    F_pre = 3.9
    T = W + 3 * F_pre
    hub = (np.abs(z - zb) < TOL) & (np.abs(x) >= 4.3 - TOL) & (np.abs(x) <= 9.3 + TOL) & (np.abs(y) <= 3.3 + TOL)
    HUB = np.where(hub)[0]
    BED = np.where(np.abs(z) < TOL)[0]
    seats = []
    for ang in (90.0, 210.0, 330.0):
        a = math.radians(ang)
        rr = x * math.cos(a) + y * math.sin(a)
        tt = -x * math.sin(a) + y * math.cos(a)
        s = np.where((np.abs(z - 3.4) < TOL) & (np.abs(rr - 50.0) <= 3.3 + TOL) & (np.abs(tt) <= 7.3 + TOL))[0]
        seats.append(s)
    log("  sets HUB %d BED %d SEATS %s" % (len(HUB), len(BED), [len(s) for s in seats]))
    cl = [(n, 3, -T / len(HUB)) for n in HUB]
    for s in seats:
        cl += [(n, 3, F_pre / len(s)) for n in s]
    job = "frame"
    write_inp(os.path.join(WD, job + ".inp"), xyz, tets, dict(BED=BED, HUB=HUB), ["BED, 1, 3, 0."], cl, ["BED"])
    run_ccx(job)
    U, S = read_frd(os.path.join(WD, job + ".frd"), len(xyz))
    tot = read_totals(os.path.join(WD, job + ".dat"))
    vm = von_mises(S)
    i_max = int(np.argmax(vm))
    hub_dz = float(U[HUB, 2].mean())
    r = dict(E_MPa=E_MOD, nu=NU, nodes=int(len(xyz)), tets=int(len(tets)), load_W_N=round(W, 2),
             hanger_T_N=round(T, 2), spring_N=F_pre, reaction=[round(v, 3) for v in (tot[0] if tot else [])],
             vm_max_MPa=round(float(vm.max()), 2), vm_p99_MPa=round(float(np.percentile(vm, 99.5)), 2),
             vm_max_at=[round(float(v), 2) for v in xyz[i_max]], hub_dz_mm=round(hub_dz, 4),
             platform_sink_mm=round(2 * abs(hub_dz), 3), u_max_mm=round(float(np.linalg.norm(U, axis=1).max()), 4))
    log("  RESULT", r)
    results["frame"] = r
    bf = boundary_faces(xyz, tets)
    vmax = float(np.percentile(vm, 99.7))
    write_ply(os.path.join(WD, "frame_vm.ply"), xyz, bf, vm, vmax)
    # same colour scale for every revision, for before/after comparisons
    write_ply(os.path.join(WD, "frame_vm_cmp.ply"), xyz, bf, vm, float(os.environ.get("FEA_CMP_VMAX", "5.5")))
    results["frame"]["color_max_MPa"] = round(vmax, 2)
    # FDM view: normal stress across the layers (frames print plate-down, so layers are normal to z)
    sz = S[:, 2]
    j_t, j_c = int(np.argmax(sz)), int(np.argmin(sz))
    sx, sy, szz, txy, tyz, tzx = S[i_max]
    pr = np.linalg.eigvalsh(np.array([[sx, txy, tzx], [txy, sy, tyz], [tzx, tyz, szz]]))
    results["frame"].update(
        sz_tension_max_MPa=round(float(sz[j_t]), 2), sz_tension_max_at=[round(float(v), 2) for v in xyz[j_t]],
        sz_compression_max_MPa=round(float(sz[j_c]), 2), sz_compression_max_at=[round(float(v), 2) for v in xyz[j_c]],
        principal_at_vm_max_MPa=[round(float(v), 2) for v in pr])
    smax = 3.5
    write_ply(os.path.join(WD, "frame_sz.ply"), xyz, bf, sz, smax, signed=True)
    results["frame"]["sz_color_range_MPa"] = smax
    log("  SZ", {k: v for k, v in results["frame"].items() if k.startswith(("sz_", "principal"))})
    json.dump(results, open(os.path.join(WD, "fea_results.json"), "w"), indent=1)

App.closeDocument(doc.Name)
log("FEA_DONE")
