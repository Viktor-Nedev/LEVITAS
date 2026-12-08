# -*- coding: utf-8 -*-
"""
LEVITAS - tool-free tensegrity floating stand
Parametric FreeCAD (PartDesign) build script.

Run headless:  FreeCADCmd build_levitas.py
Creates Levitas.FCStd (full feature tree + parameter spreadsheet + assembly)
and exports STEP / STL for every printed part and the assembly.
"""
import os, sys, math, json

import FreeCAD as App
import Part, Sketcher, Mesh, MeshPart
from FreeCAD import Vector as V

ROOT = os.environ.get("LEVITAS_ROOT", r"C:/Programming/hakaton/zeroG")
OUT = os.path.join(ROOT, "submission", "CAD")
MESH_OUT = os.path.join(ROOT, "_work", "meshes")
for d in (OUT, MESH_OUT):
    os.makedirs(d, exist_ok=True)

# --------------------------------------------------------------------------
# PARAMETERS (all mm)
# --------------------------------------------------------------------------
P = dict(
    plate_d=116.0,     # platform / base diameter
    plate_t=6.0,       # plate thickness
    gap=92.0,          # clear gap between the two plates
    hang_len=50.0,     # hanger link bearing-to-bearing length
    clr=0.3,           # sliding clearance per side (FDM)
    recess=0.4,        # heads sit below the surface by this amount
    link_b=6.0,        # thickness of every link (= print height)
    sp_neck=6.0, sp_head_w=14.0, sp_head_h=3.0, sp_r=50.0,
    hg_neck=8.0, hg_head_w=18.0, hg_head_h=4.0,
    hub_r=14.0, hub_t=6.0,
    post_ang=30.0, post_out=50.0, post_depth=14.0,
    arm_w=16.0, arm_t=14.0, arm_join=10.0,
    bel_w=30.0, bel_t=1.2, bel_g=1.6, bel_c=2.4, bel_rows=17,
    preload=2.5,
    root_fillet=4.0, rim_fillet=2.0, bed_chamfer=0.5,
    knee_fillet=8.0,   # Rev B: inner knee fillet, added after the FEA found the peak stress there
)
D = dict(P)
D["Ztot"] = 2 * P["plate_t"] + P["gap"]                         # 104
D["zb"] = (D["Ztot"] + P["hang_len"]) / 2.0                     # hanger bearing face (local)
D["za"] = D["zb"] + P["hg_head_h"] + P["recess"]                # top of anchor hub
D["sp_seat"] = P["sp_head_h"] + P["recess"]                      # spring head seat depth
D["hg_seat"] = P["hg_head_h"] + P["recess"]                      # hanger head seat depth
D["L_inst"] = D["Ztot"] - 2 * D["sp_seat"]                       # spring bearing distance installed
D["L_free"] = D["L_inst"] - P["preload"]                         # spring bearing distance as printed


def log(*a):
    sys.stdout.write(" ".join(str(x) for x in a) + "\n")
    sys.stdout.flush()


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def origin_feat(body, role):
    for f in body.Origin.OriginFeatures:
        if getattr(f, "Role", "") == role:
            return f
    raise RuntimeError("origin feature %s not found" % role)


def set_support(sk, sup):
    if hasattr(sk, "AttachmentSupport"):
        sk.AttachmentSupport = sup
    else:
        sk.Support = sup


def sketch_on_xy(body, name, z=0.0):
    sk = body.newObject("Sketcher::SketchObject", name)
    set_support(sk, [(origin_feat(body, "XY_Plane"), "")])
    sk.MapMode = "FlatFace"
    sk.AttachmentOffset = App.Placement(V(0, 0, z), App.Rotation())
    return sk


def sketch_free(body, name, placement):
    sk = body.newObject("Sketcher::SketchObject", name)
    sk.MapMode = "Deactivated"
    sk.Placement = placement
    return sk


def add_loop(sk, segs):
    """segs: ('L', (x1,y1), (x2,y2))  or  ('A', (cx,cy), r, a1, a2) [radians, CCW]"""
    ids = []
    for s in segs:
        if s[0] == "L":
            p1, p2 = s[1], s[2]
            if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) < 1e-6:
                continue
            ids.append(sk.addGeometry(Part.LineSegment(V(p1[0], p1[1], 0), V(p2[0], p2[1], 0)), False))
        else:
            c, r, a1, a2 = s[1], s[2], s[3], s[4]
            ids.append(sk.addGeometry(Part.ArcOfCircle(Part.Circle(V(c[0], c[1], 0), V(0, 0, 1), r), a1, a2), False))
    n = len(ids)
    for i in range(n):
        sk.addConstraint(Sketcher.Constraint("Coincident", ids[i], 2, ids[(i + 1) % n], 1))
    return ids


def polygon(sk, pts):
    segs = [("L", pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts))]
    ids = add_loop(sk, segs)
    # horizontal / vertical constraints keep the sketch readable in the GUI
    for gid in ids:
        g = sk.Geometry[gid]
        if abs(g.StartPoint.y - g.EndPoint.y) < 1e-9:
            sk.addConstraint(Sketcher.Constraint("Horizontal", gid))
        elif abs(g.StartPoint.x - g.EndPoint.x) < 1e-9:
            sk.addConstraint(Sketcher.Constraint("Vertical", gid))
    return ids


def rot2(p, ang):
    c, s = math.cos(ang), math.sin(ang)
    return (p[0] * c - p[1] * s, p[0] * s + p[1] * c)


def rrect(sk, cx, cy, w, h, r, ang_deg=0.0):
    """rounded rectangle centred at (cx,cy), rotated by ang_deg"""
    a = math.radians(ang_deg)
    hw, hh = w / 2.0, h / 2.0
    r = min(r, hw, hh)

    def T(p):
        q = rot2(p, a)
        return (q[0] + cx, q[1] + cy)

    hp = math.pi / 2
    segs = [
        ("L", T((-hw + r, -hh)), T((hw - r, -hh))),
        ("A", T((hw - r, -hh + r)), r, -hp + a, 0 + a),
        ("L", T((hw, -hh + r)), T((hw, hh - r))),
        ("A", T((hw - r, hh - r)), r, 0 + a, hp + a),
        ("L", T((hw - r, hh)), T((-hw + r, hh))),
        ("A", T((-hw + r, hh - r)), r, hp + a, math.pi + a),
        ("L", T((-hw, hh - r)), T((-hw, -hh + r))),
        ("A", T((-hw + r, -hh + r)), r, math.pi + a, 3 * hp + a),
    ]
    if r <= 1e-9:
        segs = [s for s in segs if s[0] == "L"]
        segs = [
            ("L", T((-hw, -hh)), T((hw, -hh))),
            ("L", T((hw, -hh)), T((hw, hh))),
            ("L", T((hw, hh)), T((-hw, hh))),
            ("L", T((-hw, hh)), T((-hw, -hh))),
        ]
    return add_loop(sk, segs)


def set_symmetric(feat):
    if hasattr(feat, "SideType"):
        try:
            feat.SideType = "Symmetric"
            return
        except Exception:
            pass
    if hasattr(feat, "Midplane"):
        feat.Midplane = True


def edges_where(shape, pred):
    return ["Edge%d" % (i + 1) for i, e in enumerate(shape.Edges) if pred(e)]


def curve_name(e):
    try:
        return e.Curve.__class__.__name__
    except Exception:
        return "?"


def is_line(e):
    return curve_name(e) in ("Line", "LineSegment")


def is_circle(e):
    return curve_name(e) == "Circle"


def try_dressup(doc, body, kind, name, base, edges, size):
    """create a fillet / chamfer; remove it again if OCC fails"""
    if not edges:
        log("  [skip] %s: no edges" % name)
        return None
    # dry run on a plain OCC shape first, so a failing dress-up never enters the tree
    shp = base.Shape
    eobjs = [shp.Edges[int(n[4:]) - 1] for n in edges]
    try:
        test = shp.makeFillet(size, eobjs) if kind == "Fillet" else shp.makeChamfer(size, eobjs)
        good = test.isValid() and abs(test.Volume - shp.Volume) > 1e-6
    except Exception as ex:
        good = False
    if not good:
        log("  [skip] %s on %d edges: OCC dry run failed" % (name, len(edges)))
        return None
    body.Tip = base
    f = body.newObject("PartDesign::" + kind, name)
    f.Base = (base, edges)
    if kind == "Fillet":
        f.Radius = size
    else:
        f.Size = size
    body.Tip = f
    doc.recompute()
    if not (f.isValid() and f.Shape.isValid()):
        raise RuntimeError("dress-up %s failed after dry run" % name)
    log("  [ok] %s on %d edges (r/size=%.2f)" % (name, len(edges), size))
    return f


def check(feat):
    body = feat.getParentGeoFeatureGroup()
    if body is not None and body.Tip != feat:
        body.Tip = feat
    App.ActiveDocument.recompute()
    if (not feat.isValid()) or (not feat.Shape.isValid()):
        raise RuntimeError("Feature failed: %s" % feat.Name)
    return feat


# --------------------------------------------------------------------------
# document + parameter sheet
# --------------------------------------------------------------------------
doc = App.newDocument("Levitas")
sheet = doc.addObject("Spreadsheet::Sheet", "Parameters")
sheet.set("A1", "Parameter")
sheet.set("B1", "Value [mm]")
sheet.set("C1", "Note")
notes = {
    "plate_d": "platform / base diameter", "plate_t": "plate thickness",
    "gap": "clear gap between plates", "hang_len": "hanger link length (bearing to bearing)",
    "clr": "FDM sliding clearance per side", "recess": "head recess below surface",
    "link_b": "link thickness = print height", "sp_head_w": "spring-link head width",
    "sp_head_h": "spring-link head height", "sp_r": "spring-link pitch radius",
    "hg_head_w": "hanger head width", "hg_head_h": "hanger head height",
    "arm_w": "post / arm width", "arm_t": "arm thickness (normal to 45 deg face)",
    "bel_t": "bellows beam thickness", "bel_g": "bellows slot width",
    "bel_rows": "bellows slot rows", "preload": "spring pre-stretch on install",
    "root_fillet": "post root fillet", "knee_fillet": "inner knee fillet (Rev B, from FEA)", "rim_fillet": "platform rim fillet",
    "bed_chamfer": "elephant-foot chamfer on bed face",
}
row = 2
for k in ["plate_d", "plate_t", "gap", "hang_len", "clr", "recess", "link_b", "sp_head_w", "sp_head_h",
          "sp_r", "hg_head_w", "hg_head_h", "arm_w", "arm_t", "bel_t", "bel_g", "bel_rows", "preload",
          "root_fillet", "knee_fillet", "rim_fillet", "bed_chamfer"]:
    sheet.set("A%d" % row, k)
    sheet.set("B%d" % row, str(P[k]))
    sheet.setAlias("B%d" % row, k)
    sheet.set("C%d" % row, notes.get(k, ""))
    row += 1
doc.recompute()

# ==========================================================================
#  PART 1 : FRAME  (printed twice - base and floating platform are identical)
# ==========================================================================
log("== Frame")
frame = doc.addObject("PartDesign::Body", "Frame")
R = P["plate_d"] / 2.0

# --- plate
sk = sketch_on_xy(frame, "Sk_Plate")
c = sk.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), R), False)
sk.addConstraint(Sketcher.Constraint("Coincident", c, 3, -1, 1))
ci = sk.addConstraint(Sketcher.Constraint("Diameter", c, P["plate_d"]))
sk.setExpression("Constraints[%d]" % ci, "Parameters.plate_d")
plate = frame.newObject("PartDesign::Pad", "Plate")
plate.Profile = sk
plate.Length = P["plate_t"]
plate.setExpression("Length", "Parameters.plate_t")
check(plate)

# --- anchor hub (revolved: flat seat on top, 45 deg self-supporting cone below)
za, hub_r, hub_t = D["za"], P["hub_r"], P["hub_t"]
z_cone_tip = za - hub_t - hub_r
sk = sketch_free(frame, "Sk_AnchorHub", App.Placement(V(0, 0, 0), App.Rotation(V(1, 0, 0), 90)))
polygon(sk, [(0, z_cone_tip), (hub_r, za - hub_t), (hub_r, za), (0, za)])
hub = frame.newObject("PartDesign::Revolution", "AnchorHub")
hub.Profile = sk
hub.ReferenceAxis = (sk, ["V_Axis"])
hub.Angle = 360
check(hub)

# --- post + 45 deg gooseneck arm (one profile, padded symmetric)
uo, ui = P["post_out"], P["post_out"] - P["post_depth"]
uj = P["arm_join"]
dz = P["arm_t"] * math.sqrt(2.0)
z_po = za - (uo - uj)                  # top of post (outer)
low = lambda u: za + uj - u - dz       # lower 45 deg face
prof = [(uo, 1.0), (uo, z_po), (uj, za), (0.0, za), (0.0, low(0.0)), (ui, low(ui)), (ui, 1.0)]
rot_arm = App.Rotation(V(0, 0, 1), P["post_ang"]).multiply(App.Rotation(V(1, 0, 0), 90))
sk = sketch_free(frame, "Sk_PostArm", App.Placement(V(0, 0, 0), rot_arm))
polygon(sk, prof)
postarm = frame.newObject("PartDesign::Pad", "PostArm")
postarm.Profile = sk
postarm.Length = P["arm_w"]
set_symmetric(postarm)
postarm.setExpression("Length", "Parameters.arm_w")
check(postarm)
tip = postarm

# --- fillet at the post root (spreads the across-layer stress)
ca, sa = math.cos(math.radians(P["post_ang"])), math.sin(math.radians(P["post_ang"]))


def ut(p):
    return (p.x * ca + p.y * sa, -p.x * sa + p.y * ca)


# --- Rev B: fillet the inner (re-entrant) knee, where the FEA of Rev A found the peak stress
def knee_edge(e):
    if not is_line(e):
        return False
    for v in e.Vertexes:
        u, t = ut(v.Point)
        if abs(u - ui) > 1e-3 or abs(v.Point.z - low(ui)) > 1e-3:
            return False
    return True


f = try_dressup(doc, frame, "Fillet", "KneeFillet", tip, edges_where(tip.Shape, knee_edge), P["knee_fillet"])
if f is None:
    raise RuntimeError("KneeFillet failed")
f.setExpression("Radius", "Parameters.knee_fillet")
check(f)
tip = f


def root_edge(e):
    if not is_line(e):
        return False
    if any(abs(v.Point.z - P["plate_t"]) > 1e-4 for v in e.Vertexes):
        return False
    u, t = ut(e.CenterOfMass if hasattr(e, "CenterOfMass") else (e.Vertexes[0].Point + e.Vertexes[1].Point) * 0.5)
    return (ui - 0.2) <= u <= (uo + 0.2) and abs(t) <= P["arm_w"] / 2 + 0.2


f = try_dressup(doc, frame, "Fillet", "PostRootFillet", tip, edges_where(tip.Shape, root_edge), P["root_fillet"])
if f:
    tip = f


# --- soften the long arm edges
def arm_edge(e):
    if not is_line(e):
        return False
    pts = [v.Point for v in e.Vertexes]
    ts = [ut(p)[1] for p in pts]
    if ts[0] * ts[1] <= 0:          # only edges lying in one side face
        return False
    for p in pts:
        u, t = ut(p)
        if abs(abs(t) - P["arm_w"] / 2) > 1e-3:
            return False
        if p.z < P["plate_t"] + P["root_fillet"] - 0.01:
            return False
    m = (pts[0] + pts[1]) * 0.5
    u, t = ut(m)
    return u > hub_r + 1.0


def arm_diag(e):
    if not arm_edge(e):
        return False
    p0, p1 = e.Vertexes[0].Point, e.Vertexes[1].Point
    return abs(p0.z - p1.z) > 1.0 and abs(ut(p0)[0] - ut(p1)[0]) > 1.0


f = None
for rad in (2.0, 1.5, 1.0):
    for sel in (arm_edge, arm_diag):
        f = try_dressup(doc, frame, "Fillet", "ArmEdgeFillet", tip, edges_where(tip.Shape, sel), rad)
        if f:
            break
    if f:
        break
if f:
    tip = f

# --- hanger head seat (pocket) + hanger slot, both open to -Y
sk = sketch_on_xy(frame, "Sk_HangerSeat", za)
rrect(sk, 0, 0, P["hg_head_w"] + 2 * P["clr"], P["link_b"] + 2 * P["clr"], 0.8)
seat = frame.newObject("PartDesign::Pocket", "HangerSeat")
seat.Profile = sk
seat.Length = D["hg_seat"]
check(seat)

slot_w = P["hg_neck"] + 2 * P["clr"]
y_close = P["link_b"] / 2 + P["clr"]
y_open = -(hub_r + 8.0)
sk = sketch_on_xy(frame, "Sk_HangerSlot", za)
rrect(sk, 0, (y_close + y_open) / 2, slot_w, y_close - y_open, 0.8)
hslot = frame.newObject("PartDesign::Pocket", "HangerSlot")
hslot.Profile = sk
hslot.Length = 25.0
check(hslot)

# --- spring-link seat (pocket on the bed face) + radial keyhole slot
r_sp = P["sp_r"]
sk = sketch_on_xy(frame, "Sk_SpringSeat", 0.0)
rrect(sk, 0, r_sp, P["sp_head_w"] + 2 * P["clr"], P["link_b"] + 2 * P["clr"], 0.8)
sseat = frame.newObject("PartDesign::Pocket", "SpringSeat")
sseat.Profile = sk
sseat.Length = D["sp_seat"]
sseat.Reversed = True
check(sseat)

s_w = P["sp_neck"] + 2 * P["clr"]
s_in = r_sp - P["link_b"] / 2 - P["clr"]
s_outer = R + 4.0
sk = sketch_on_xy(frame, "Sk_SpringSlot", 0.0)
rrect(sk, 0, (s_in + s_outer) / 2, s_w, s_outer - s_in, 0.6)
sslot = frame.newObject("PartDesign::Pocket", "SpringSlot")
sslot.Profile = sk
sslot.Type = "ThroughAll"
sslot.Reversed = True
check(sslot)

pp = frame.newObject("PartDesign::PolarPattern", "SpringSeatPattern")
pp.Originals = [sseat, sslot]
pp.Axis = (origin_feat(frame, "Z_Axis"), [""])
pp.Angle = 360
pp.Occurrences = 3
check(pp)
tip = pp


# --- platform rim fillet + elephant-foot chamfer on the bed face
def rim_top(e):
    return (is_circle(e) and abs(e.Curve.Radius - R) < 1e-3
            and abs(e.CenterOfMass.z - P["plate_t"]) < 1e-3)


f = try_dressup(doc, frame, "Fillet", "RimFillet", tip, edges_where(tip.Shape, rim_top), P["rim_fillet"])
if f:
    tip = f


def bed_edge(e):
    return all(abs(v.Point.z) < 1e-4 for v in e.Vertexes) and len(e.Vertexes) > 0


f = try_dressup(doc, frame, "Chamfer", "BedChamfer", tip, edges_where(tip.Shape, bed_edge), P["bed_chamfer"])
if f is None:
    def bed_rim(e):
        return bed_edge(e) and is_circle(e) and abs(e.Curve.Radius - R) < 1e-3
    f = try_dressup(doc, frame, "Chamfer", "BedChamfer", tip, edges_where(tip.Shape, bed_rim), P["bed_chamfer"])
if f:
    tip = f

# --- engraved logo on the bed face (= top face of the floating platform, reads correctly from above)
try:
    import Draft
    font = None
    for cand in ("C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/arial.ttf"):
        if os.path.exists(cand):
            font = cand
            break
    ss = Draft.make_shapestring(String="LEVITAS", FontFile=font, Size=6.0, Tracking=2.2)
    doc.recompute()
    bb = ss.Shape.BoundBox
    cx, cy = (bb.XMin + bb.XMax) / 2, (bb.YMin + bb.YMax) / 2
    ss.Placement = App.Placement(V(0, -37.0, 0), App.Rotation(V(0, 1, 0), 180)).multiply(
        App.Placement(V(-cx, -cy, 0), App.Rotation()))
    doc.recompute()
    sk_logo = Draft.make_sketch([ss], autoconstraints=False, name="Sk_Logo")
    doc.recompute()
    doc.removeObject(ss.Name)
    frame.addObject(sk_logo)
    sk_logo.MapMode = "Deactivated"
    doc.recompute()
    logo = frame.newObject("PartDesign::Pocket", "LogoEngrave")
    logo.Profile = sk_logo
    logo.Length = 0.6
    check(logo)
    log("  logo sketch normal:", sk_logo.Placement.Rotation.multVec(V(0, 0, 1)))
    if abs(logo.Shape.Volume - tip.Shape.Volume) < 1.0:
        logo.Reversed = True
        check(logo)
    if abs(logo.Shape.Volume - tip.Shape.Volume) < 1.0 or logo.Shape.BoundBox.ZMin < -1e-3:
        raise RuntimeError("logo pocket went the wrong way")
    tip = logo
    log("  [ok] LogoEngrave, removed %.1f mm3" % (tip.BaseFeature.Shape.Volume - tip.Shape.Volume))
except Exception as ex:
    log("  [skip] logo:", ex)
    frame.Tip = tip
frame.Tip = tip
doc.recompute()


# ==========================================================================
#  PART 2 : SPRING LINK  (compliant bellows tension member, printed x3)
# ==========================================================================
def build_spring(name, gap):
    log("== %s (gap %.3f)" % (name, gap))
    b = doc.addObject("PartDesign::Body", name)
    hw, hh = P["sp_head_w"] / 2, P["sp_head_h"]
    nw = P["sp_neck"] / 2
    bw = P["bel_w"] / 2
    rows = int(P["bel_rows"])
    t = P["bel_t"]
    bel_h = (rows + 1) * t + rows * gap
    Lb = D["L_free"] + (gap - P["bel_g"]) * rows      # bearing distance for this variant
    y_h2 = hh + Lb
    y_b0 = hh + (Lb - bel_h) / 2
    y_b1 = y_b0 + bel_h
    ytot = y_h2 + hh
    pts = [(-hw, 0), (hw, 0), (hw, hh), (nw, hh), (nw, y_b0), (bw, y_b0), (bw, y_b1), (nw, y_b1),
           (nw, y_h2), (hw, y_h2), (hw, ytot), (-hw, ytot), (-hw, y_h2), (-nw, y_h2), (-nw, y_b1),
           (-bw, y_b1), (-bw, y_b0), (-nw, y_b0), (-nw, hh), (-hw, hh)]
    sk = sketch_on_xy(b, "Sk_LinkOutline")
    polygon(sk, pts)
    pad = b.newObject("PartDesign::Pad", "LinkBody")
    pad.Profile = sk
    pad.Length = P["link_b"]
    pad.setExpression("Length", "Parameters.link_b")
    check(pad)

    cA = P["bel_c"]
    pitch = 2 * (t + gap)
    y_row0 = y_b0 + t + gap / 2
    # row type A: central slot (beam pairs joined at the outer edges)
    sk = sketch_on_xy(b, "Sk_BellowsSlotA", P["link_b"])
    xa = bw - cA
    rrect(sk, 0, y_row0, 2 * xa, gap, gap / 2)
    pa = b.newObject("PartDesign::Pocket", "BellowsSlotA")
    pa.Profile = sk
    pa.Type = "ThroughAll"
    check(pa)
    # row type B: two edge slots (beam pairs joined in the centre)
    y_row1 = y_row0 + t + gap
    sk = sketch_on_xy(b, "Sk_BellowsSlotB", P["link_b"])
    x_in, x_out = cA / 2, bw + 3.0
    rrect(sk, (x_in + x_out) / 2, y_row1, x_out - x_in, gap, gap / 2)
    rrect(sk, -(x_in + x_out) / 2, y_row1, x_out - x_in, gap, gap / 2)
    pb = b.newObject("PartDesign::Pocket", "BellowsSlotB")
    pb.Profile = sk
    pb.Type = "ThroughAll"
    check(pb)
    nA = (rows + 1) // 2
    nB = rows // 2
    la = b.newObject("PartDesign::LinearPattern", "BellowsPatternA")
    la.Originals = [pa]
    la.Direction = (origin_feat(b, "Y_Axis"), [""])
    la.Length = (nA - 1) * pitch
    la.Occurrences = nA
    check(la)
    lb = b.newObject("PartDesign::LinearPattern", "BellowsPatternB")
    lb.Originals = [pb]
    lb.Direction = (origin_feat(b, "Y_Axis"), [""])
    lb.Length = (nB - 1) * pitch
    lb.Occurrences = nB
    check(lb)
    tip = lb

    def head_corner(e):
        if not is_line(e):
            return False
        p0, p1 = e.Vertexes[0].Point, e.Vertexes[1].Point
        if abs(p0.x - p1.x) > 1e-6 or abs(p0.y - p1.y) > 1e-6:
            return False
        return abs(abs(p0.x) - hw) < 1e-4 and any(abs(p0.y - yy) < 1e-4 for yy in (0, hh, y_h2, ytot))

    f = try_dressup(doc, b, "Fillet", "HeadCornerFillet", tip, edges_where(tip.Shape, head_corner), 1.0)
    if f:
        tip = f

    def bel_corner(e):
        if not is_line(e):
            return False
        p0, p1 = e.Vertexes[0].Point, e.Vertexes[1].Point
        if abs(p0.x - p1.x) > 1e-6 or abs(p0.y - p1.y) > 1e-6:
            return False
        return any(abs(abs(p0.x) - xx) < 1e-4 for xx in (nw, bw)) and any(abs(p0.y - yy) < 1e-4 for yy in (y_b0, y_b1))

    f = try_dressup(doc, b, "Fillet", "BellowsBlendFillet", tip, edges_where(tip.Shape, bel_corner), 2.0)
    if f:
        tip = f
    b.Tip = tip
    doc.recompute()
    return b, dict(bel_h=bel_h, L=Lb, total=ytot, y_b0=y_b0, y_b1=y_b1)


spring, sp_info = build_spring("SpringLink", P["bel_g"])
spring_inst, spi_info = build_spring("SpringLink_Installed", P["bel_g"] + P["preload"] / P["bel_rows"])

# ==========================================================================
#  PART 3 : HANGER LINK  (rigid central tension member, printed x1)
# ==========================================================================
log("== HangerLink")
hanger = doc.addObject("PartDesign::Body", "HangerLink")
hw, hh, nw = P["hg_head_w"] / 2, P["hg_head_h"], P["hg_neck"] / 2
Lh = P["hang_len"]
ytot_h = Lh + 2 * hh
sk = sketch_on_xy(hanger, "Sk_HangerOutline")
polygon(sk, [(-hw, 0), (hw, 0), (hw, hh), (nw, hh), (nw, hh + Lh), (hw, hh + Lh), (hw, ytot_h), (-hw, ytot_h),
             (-hw, hh + Lh), (-nw, hh + Lh), (-nw, hh), (-hw, hh)])
hpad = hanger.newObject("PartDesign::Pad", "HangerBody")
hpad.Profile = sk
hpad.Length = P["link_b"]
hpad.setExpression("Length", "Parameters.link_b")
check(hpad)
# lightening window - keeps the 2 x 2.5 mm side rails, saves material and reads as "tension member"
sk = sketch_on_xy(hanger, "Sk_HangerWindow", P["link_b"])
rrect(sk, 0, hh + Lh / 2, 3.0, Lh - 16.0, 1.5)
hwin = hanger.newObject("PartDesign::Pocket", "HangerWindow")
hwin.Profile = sk
hwin.Type = "ThroughAll"
check(hwin)
tip = hwin


def h_corner(e):
    if not is_line(e):
        return False
    p0, p1 = e.Vertexes[0].Point, e.Vertexes[1].Point
    if abs(p0.x - p1.x) > 1e-6 or abs(p0.y - p1.y) > 1e-6:
        return False
    return abs(abs(p0.x) - hw) < 1e-4


f = try_dressup(doc, hanger, "Fillet", "HeadCornerFillet", tip, edges_where(tip.Shape, h_corner), 1.0)
if f:
    tip = f
hanger.Tip = tip
doc.recompute()

# ==========================================================================
#  ASSEMBLY  (links to the bodies, world placements)
# ==========================================================================
log("== Assembly")
Z = D["Ztot"]
asm = doc.addObject("App::Part", "Assembly")


def mk_link(name, target, plc):
    l = doc.addObject("App::Link", name)
    l.setLink(target)
    l.Placement = plc
    asm.addObject(l)
    return l


def plc_from_axes(xa, ya, za_, t):
    m = App.Matrix(xa.x, ya.x, za_.x, t.x,
                   xa.y, ya.y, za_.y, t.y,
                   xa.z, ya.z, za_.z, t.z,
                   0, 0, 0, 1)
    return App.Placement(m)


placements = {}
placements["Frame_Base"] = (frame, App.Placement())
placements["Frame_Platform"] = (frame, App.Placement(V(0, 0, Z), App.Rotation(V(0, 1, 0), 180)))
# hanger: local x -> world x, local y -> world z, local z -> world -y
placements["Hanger"] = (hanger, plc_from_axes(V(1, 0, 0), V(0, 0, 1), V(0, -1, 0),
                                              V(0, P["link_b"] / 2, Z - D["zb"] - P["hg_head_h"])))
for nm, ang in (("Spring_A", 90.0), ("Spring_B", 210.0), ("Spring_C", 330.0)):
    a = math.radians(ang)
    rhat = V(math.cos(a), math.sin(a), 0)
    that = V(-math.sin(a), math.cos(a), 0)
    t0 = rhat * (P["sp_r"] - P["link_b"] / 2) + V(0, 0, P["recess"])
    placements[nm] = (spring_inst, plc_from_axes(that, V(0, 0, 1), rhat, t0))

links = {}
for nm, (tgt, plc) in placements.items():
    links[nm] = mk_link(nm, tgt, plc)
doc.recompute()

# hide reference-only bodies from the root view in the GUI file
for o in (spring_inst,):
    o.Label = "SpringLink_Installed (reference, preloaded state)"

# ==========================================================================
#  QA : validity, volumes, interference, clearances
# ==========================================================================
log("== QA")
report = {"params": P, "derived": {k: D[k] for k in ("Ztot", "zb", "za", "sp_seat", "hg_seat", "L_inst", "L_free")}}
parts = {"Frame": frame, "SpringLink": spring, "HangerLink": hanger}
report["parts"] = {}
for nm, b in parts.items():
    s = b.Shape
    bb = s.BoundBox
    report["parts"][nm] = dict(valid=s.isValid(), solids=len(s.Solids), volume_mm3=round(s.Volume, 1),
                               bbox=[round(bb.XLength, 2), round(bb.YLength, 2), round(bb.ZLength, 2)])
    log(nm, report["parts"][nm])
report["spring"] = sp_info
report["spring_installed"] = spi_info

placed = {nm: Part.getShape(l) for nm, l in links.items()}
inter = {}
names = list(placed)
for i in range(len(names)):
    for j in range(i + 1, len(names)):
        a, b2 = placed[names[i]], placed[names[j]]
        if not a.BoundBox.intersect(b2.BoundBox):
            continue
        try:
            v = a.common(b2).Volume
        except Exception as ex:
            v = -1
        d = a.distToShape(b2)[0]
        inter["%s|%s" % (names[i], names[j])] = dict(common_mm3=round(v, 4), min_dist=round(d, 3))
report["interference"] = inter
for k, v in inter.items():
    log("  ", k, v)

# ==========================================================================
#  EXPORT
# ==========================================================================
log("== Export")
import Import


def export_step(objs, path):
    Import.export(objs, path)
    log("  STEP", path)


def export_stl(shape, path, lin=0.01, ang=0.0873):
    m = MeshPart.meshFromShape(Shape=shape, LinearDeflection=lin, AngularDeflection=ang, Relative=False)
    m.write(path)
    log("  STL ", path, m.CountFacets, "facets")


export_step([frame], os.path.join(OUT, "Levitas_Frame_x2.step"))
export_step([spring], os.path.join(OUT, "Levitas_SpringLink_x3.step"))
export_step([hanger], os.path.join(OUT, "Levitas_HangerLink_x1.step"))
export_stl(frame.Shape, os.path.join(OUT, "Levitas_Frame_x2.stl"))
export_stl(spring.Shape, os.path.join(OUT, "Levitas_SpringLink_x3.stl"))
export_stl(hanger.Shape, os.path.join(OUT, "Levitas_HangerLink_x1.stl"))

# assembly STEP as one compound of named solids (robust in every CAD package)
asm_objs = []
for nm, shp in placed.items():
    o = doc.addObject("Part::Feature", "STEP_" + nm)
    o.Shape = shp
    o.Label = nm
    asm_objs.append(o)
doc.recompute()
export_step(asm_objs, os.path.join(OUT, "Levitas_Assembly.step"))
for o in asm_objs:
    doc.removeObject(o.Name)
doc.recompute()

# render meshes (world coordinates) for the visualisation pipeline
for nm, shp in placed.items():
    export_stl(shp, os.path.join(MESH_OUT, nm + ".stl"), lin=0.01, ang=0.05)
for nm, b in parts.items():
    export_stl(b.Shape, os.path.join(MESH_OUT, "part_" + nm + ".stl"), lin=0.01, ang=0.05)

fc = os.path.join(OUT, "Levitas.FCStd")
doc.saveAs(fc)
log("  saved", fc)
with open(os.path.join(ROOT, "_work", "qa_report.json"), "w") as fh:
    json.dump(report, fh, indent=2)
log("DONE")
