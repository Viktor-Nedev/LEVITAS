# LEVITAS — a string-free tensegrity stand that floats on printed geometry alone

A string-free 3D-printed tensegrity stand: the top floats 92 mm above the base on one tension link, kept level by printed bellows springs. 6 parts, one plate, zero supports.

---

## Inspiration

Tensegrity "floating" tables look like a magic trick: the top hovers above the base and nothing seems to hold it up. Almost every printable version cheats, though. They hang the top on fishing line or chain, glue the strings in, and then wobble because a string can never be tensioned exactly right.

For **Defying Gravity** I wanted a version that is **100 % printed geometry**: no strings, no screws, no glue, no magnets. It also had to be stable enough to hold a mug of coffee or a plant pot, and it had to come off the printer in one session, ready to clip together.

## What it does

![hero](Renders/01_hero.png)

* **The platform floats.** A Ø116 mm platform hovers with a **92 mm clear gap** over an identical base (overall height 104 mm). Every connection between the two halves is in tension.
* **One rigid link carries the load in pure tension.** The base frame's gooseneck arm reaches *up* over the centre. The platform's identical arm reaches *down*. The **HangerLink** joins the two hubs, so the weight on the platform pulls the hanger, and the hanger hangs from the base. On its way to the table the load travels *upwards* through the hanger. The two arms pass each other with **16.6 mm of clearance** and never touch.
* **Three printed springs keep it level.** Three **bellows SpringLinks** at 120° pull the platform rim towards the base with a 2.5 mm preload (3.3–3.9 N each). When the platform tilts, one spring stretches further and pulls it back level. The springs also absorb print tolerances, so the structure never goes slack.
* **Tension-locked keyhole seats.** Every link ends in a T-head that drops into a counterbored pocket 0.4 mm below the surface. Load pulls each head *deeper* into its pocket, so the more weight is on the stand, the more firmly it is locked.
* **Rated load: 2 kg centred**, with a 3.5–4× tilt-stability margin. 500 g placed 40 mm off-centre tilts it by only ≈ 2°, and every link stays taut. Under the full 2 kg the platform sinks less than 1 mm (FEA).
* **It fails safe.** Overloaded, LEVITAS leans over long before anything breaks: it loses tilt stability at ≈ 7–8 kg, while the first printed layer would only separate at ≈ 18 kg.

![turntable](Renders/13_turntable.gif)

![force flow](Renders/10_force_flow.png)
*How the load gets to the table. It goes down the platform frame, **up** through the hanger, and down the base frame. Both frames work in bending, and every link between them is in tension.*

![in use](Renders/04_in_use_mug.png)

### Parts (all on one print plate)

| Part | Qty | Size (mm) | Role |
|---|---|---|---|
| Frame | 2 | Ø116 plate, 125 × 124 × 81.4 | **The same part twice**: base, and platform flipped 180° |
| HangerLink | 1 | 58 × 18 × 6 (50 bearing-to-bearing) | Rigid tension member that carries the load |
| SpringLink | 3 | 100.7 × 30 × 6 | 17-row printed bellows spring, k ≈ 1.3–1.5 N/mm |

3 unique parts, 6 printed parts, 0 non-printed parts.

![exploded](Renders/05_exploded.png)

## How I built it

**CAD: FreeCAD 26.3, Part Design workbench, parametric.**

* Every dimension comes from **one table of 22 named driving parameters**: plate diameter and thickness, gap, hanger length, sliding clearance, head recess, link thickness, head sizes, arm size, bellows beam/slot/rows, preload, fillets (including the FEA-driven knee fillet) and the elephant-foot chamfer. The table is stored in the model as the `Parameters` spreadsheet.
* I built the model with FreeCAD's Python API (`CAD/build_levitas.py`). Change a parameter and one run regenerates all three Part Design bodies, the assembly, the interference checks and the STEP/STL exports. Inside the FCStd, plate diameter, plate thickness, arm width and link thickness are also bound live to the spreadsheet through expressions.
* **Frame feature tree:** `Plate` → `AnchorHub` (revolution with a 45° cone underneath) → `PostArm` (45° gooseneck, symmetric pad) → `KneeFillet` r8 (Rev B, added because of the FEA) → `PostRootFillet` r4 → `ArmEdgeFillet` r1 → `HangerSeat` + `HangerSlot` (keyhole) → `SpringSeat` + `SpringSlot` → `SpringSeatPattern` (polar ×3) → `RimFillet` r2 → `BedChamfer` 0.5 → `LogoEngrave`.
* **Assembly:** an `App::Part` uses `App::Link`s to the same Frame body twice (base, and platform rotated 180° about Y), plus the hanger and three springs. A separate `SpringLink_Installed` body models the spring in its stretched, preloaded state, so I could check the installed geometry.
* **Verification:** all bodies are valid single solids. A boolean **interference check between every pair of parts gives 0.000 mm³** of common volume, and the minimum frame-to-frame distance is 16.6 mm.
* **Simulation:** finite-element analysis of the spring and the frame with **Gmsh + CalculiX** (see *Checking the numbers with FEA* below).
* **Renders:** Blender (Cycles), including the FEA stress maps. **Slicing:** PrusaSlicer 2.9.7.

![feature tree](CAD/FreeCAD_feature_tree.png)
![parameters](CAD/FreeCAD_parameters_sheet.png)

## Engineering numbers

| Check | Value |
|---|---|
| Hanger tension at 2 kg | T = W + 3·F_pre = 19.6 + 11.7 ≈ **31 N** (upper bound, F_pre = 3.9 N) |
| Hanger neck stress (8 × 6 mm) | ≈ 0.7 MPa |
| Post bending at 2 kg | M ≈ 31 N × 43 mm ≈ 1.35 N·m, S ≈ 522 mm³ → **σ ≈ 2.6 MPa** by hand, **3.3 MPa** by FEA |
| Stress across the layers (FEA) | max tension **3.2 MPa** (outer face of the post) vs. PETG interlayer strength ≈ 20 MPa → **safety factor ≈ 6**. The highest von Mises stress, 4.1 MPa at the hub seat, runs along the layers |
| Bellows spring | beams 1.2 mm, slots 1.6 mm, bridges 2.4 mm, 17 rows → **k ≈ 1.56 N/mm** by hand (E = 2.1 GPa), **1.32–1.54 N/mm** by FEA (E = 1.8–2.1 GPa) |
| Spring preload | 2.5 mm → **3.3–3.9 N** per spring, bellows peak stress 6.8–7.9 MPa |
| Worst case while clipping in | ≈ 7 mm stretch → 19–22 MPa, below PETG yield (~50 MPa), so it survives repeated assembly |
| Tilt stability at 2 kg | restoring 4950–5850 N·mm/rad vs. overturning ≈ 1430 N·mm/rad → **3.5–4× margin** |
| Off-centre load | 500 g at 40 mm → 2.0–2.4° tilt. The spring force changes by ≈ 2.8 N, less than the preload, so all links stay in tension |
| Platform sink at 2 kg (FEA) | ≈ 0.94 mm. The springs keep ≈ 1.5 mm of their 2.5 mm stretch, so they stay taut at the full rating |
| Print-tolerance stack-up | hanger ± 0.1, two seat heights ± 0.2 each, spring ± 0.2 → preload 2.5 ± 0.7 mm. At 1.8 mm the springs still keep ≈ 0.9 mm of stretch at 2 kg; at 3.2 mm the bellows peak is only ≈ 10 MPa |

![section](Renders/06_cross_section.png)
*Half-section: the base arm (right) lifts the hanger's upper head and the platform arm (left) hangs on its lower head. Blue = cut frames, yellow = cut hanger.*

## Checking the numbers with FEA

The hand calculations above decide whether LEVITAS works, so I checked the two parts that matter most with finite-element analysis. One is the bellows spring, since everything depends on its stiffness. The other is the frame, the only part loaded across its layers.

* **Pipeline:** the solids come straight from the FreeCAD model. **Gmsh** meshes them with 10-node quadratic tetrahedra and **CalculiX** solves the linear-static case. A Python script then reads the results, computes von Mises and layer stresses and writes colour-mapped meshes. For the renders, Blender maps those colours onto the fine CAD surface (interpolated at the nearest point of the FEA surface), so the pictures show the real geometry, not the coarse analysis mesh. Everything is in `FEA/fea_levitas.py`, and the numbers are in `FEA/fea_results.json`.
* **Material:** PETG with E = 1.8 GPa (on the safe side for printed parts; the datasheet gives ≈ 2.1 GPa) and ν = 0.38.
* **SpringLink:** a quarter-symmetry model with 131 k nodes, stretched 2.5 mm under displacement control. The stiffness comes from the reaction force. Refining the mesh from 0.75 to 0.5 mm changed k by less than 2.5 %.
* **Frame:** 123 k nodes. The bed face is fixed, the hub carries the hanger tension T = 31.3 N (2 kg plus three spring preloads), and each spring seat carries 3.9 N.

![FEA spring](Renders/08_FEA_spring_link.png)

| Quantity | Hand calc (E = 2.1 GPa) | FEA, E = 2.1 GPa | FEA, E = 1.8 GPa |
|---|---|---|---|
| Spring stiffness k | 1.56 N/mm | 1.54 N/mm | 1.32 N/mm |
| Spring force at the 2.5 mm preload | 3.9 N | 3.9 N | 3.3 N |
| Bellows peak stress at preload | 7.7 MPa | 7.9 MPa | 6.8 MPa |
| Bellows peak stress at 7 mm | 21.6 MPa | 22.1 MPa | 18.9 MPa |
| Frame post bending stress | 2.6 MPa | 3.3 MPa | 3.3 MPa |
| Inner knee peak, Rev A → Rev B | — | 5.1 → 3.9 MPa | 5.1 → 3.9 MPa |
| Platform sink at 2 kg | — | 0.81 mm | 0.94 mm |

*The FEA ran at E = 1.8 GPa. The E = 2.1 GPa column is the same linear solution scaled with the modulus. In the frame the stresses come from the applied loads, so they do not depend on E.*

![FEA frame](Renders/09_FEA_frame.png)

**What the FEA told me:**

* **The bellows formula holds.** At the same modulus it is within 1.5 % of the FEA. The real uncertainty is the stiffness of the printed PETG, so I quote k = 1.3–1.5 N/mm and design for the low end. Even at 1.32 N/mm each spring still pulls with 3.3 N.
* **The hand calc missed one thing.** The post bends ≈ 25 % harder than the simple beam estimate, and in the first version the sharp inner corner of the knee was a hot spot. So I changed the design (Rev B, below).
* **The preload has to be 2.5 mm.** At 2 kg both frames flex, and the platform sinks ≈ 0.94 mm. That uses up part of the spring stretch. With 2.5 mm of preload, ≈ 1.5 mm remains and the springs stay taut. With a 1 mm preload almost nothing would be left.

### The FEA changed the design: Rev B

![knee Rev A vs Rev B](Renders/12_FEA_knee_revA_vs_revB.png)

In Rev A the inner corner of the knee was sharp. Its peak stress depended on the mesh: 4.7 MPa with 2.2 mm elements, 5.1–5.3 MPa with 2.0 mm elements. A peak that keeps rising as the mesh gets finer is a stress singularity, so the honest fix is geometric, not a finer mesh. I added one parameter, `knee_fillet` = 8 mm, and one feature, `KneeFillet`. The build script regenerated every part, the interference checks and the exports, and I ran the same FEA again on the same 2.0 mm mesh size.

| Frame at 2 kg | Rev A (sharp knee) | Rev B (`KneeFillet` r8) |
|---|---|---|
| Inner knee peak, von Mises | 5.1 MPa (mesh dependent) | **3.9 MPa (−24 %)** |
| Inner knee, compression across the layers | 5.9 MPa | **3.8 MPa (−35 %)** |
| Highest stress in the part | 5.1 MPa at the knee | 4.1 MPa at the hub seat, along the layers |
| Max tension across the layers | 3.3 MPa | 3.2 MPa |
| Platform sink | 0.95 mm | 0.94 mm |
| Plate: filament / print time (PrusaSlicer) | 134.99 g / 6 h 50 min 11 s | 135.04 g / 6 h 50 min 20 s |

The fix costs 0.05 g of PETG and 9 seconds of print time, and the knee is no longer the weak spot.

### Stress across the layers

![layer stress](Renders/11_FEA_layer_stress.png)

An FDM part is weakest between its layers, so von Mises alone is not the right check. The frames print plate-down, so the layers are horizontal and the stress that can pull them apart is the vertical normal stress, σz. This map shows it: red pulls layers apart, blue presses them together.

* The post works like a bent beam. Its inner face is in compression and its outer face in tension.
* The worst **tension across the layers is 3.2 MPa**, on the outer face near the root. PETG layers hold ≈ 20 MPa, so the **safety factor is ≈ 6**.
* The knee hot spot is **compression**: it presses the layers together and cannot open them. The fillet still cut it by 35 %.

## Limits: what fails first

Everything above is linear, so I scaled the results to find the load at which each failure mode would start. All values are for a load centred on the platform.

| Load | What happens |
|---|---|
| **2 kg** | Rated load. 3.5–4× tilt-stability margin, every link taut, platform sinks 0.94 mm |
| **≈ 7–8 kg** | Tilt stability runs out. The springs' restoring stiffness (1.5·k·r² = 4950–5850 N·mm/rad) equals the overturning effect of the load (W × 73 mm), so the platform would lean over |
| **≈ 8.5 kg** | The frames have flexed by the full 2.5 mm preload and the springs go slack |
| **≈ 18 kg** | Tension across the layers reaches ≈ 20 MPa: the first layer line at the post root would open |
| **≈ 38 kg** | The hub seat reaches PETG's yield strength (≈ 50 MPa) |

So LEVITAS fails safe. Overloaded, it leans over at less than half the load that would break a part, and the weak direction of the print, across the layers, is not the first thing to go.

## Design for Additive Manufacturing

* **No supports anywhere.** Gooseneck arms are exactly 45°, the hub has a 45° cone underneath, and the seat pockets are closed with short bridges.
* **Tolerances made for FDM:** 0.3 mm per side sliding clearance on every neck and slot. T-heads sit 0.4 mm below the surface for a positive lock. A **0.5 mm elephant-foot chamfer** runs round the bed face of the frames.
* **Load follows the extrusion lines.** The links print flat (6 mm tall), so tension runs *along* the perimeters and never pulls layers apart. The 1.2 mm bellows beams are filled entirely with continuous perimeter lines from PrusaSlicer's Arachne generator, with no infill and no gaps.
* **Frames print plate-down.** The only cross-layer load is post bending. The FEA puts the worst tension across the layers at 3.2 MPa, a safety factor of ≈ 6, and the FEA-driven knee fillet takes the peak out of the corner (see above).
* **Same part twice.** Base and platform are one STL. The logo is engraved into the *bed face*, so on the flipped platform it reads on top, and the bed face gives it a crisp finish.
* **Tolerance-tolerant by design.** The rigid hanger sets the height, and the compliant springs take up any print error, so a slightly over- or under-sized print never rattles or binds. A worst-case stack-up of ± 0.7 mm only moves the preload between 1.8 and 3.2 mm, and both ends still work.

![detail](Renders/07_detail_spring_link.png)

## Slicer setup

![slicer](Slicer/01_PrusaSlicer_sliced_plate.png)

| Setting | Value |
|---|---|
| Slicer / printer | PrusaSlicer 2.9.7, Prusa CORE One, 0.4 mm nozzle |
| Material | Prusament PETG |
| Layer height | 0.20 mm (STRUCTURAL profile) |
| Perimeters / top / bottom | 4 / 5 / 4 |
| Infill | 25 % gyroid |
| Supports | **None** |
| Brim | None (chamfered bed edges) |
| Orientation | Frames plate-down; all links flat |
| Plate | All 6 parts on one 250 × 220 plate |
| Result | **407 layers, 6 h 51 min, 135 g PETG (44.2 m)** |

The `.3mf` project with all settings is included: `Slicer/Levitas_plate_PrusaCOREOne_PETG.3mf`. It holds the Rev B frames. The screenshot was taken just before the knee fillet was added, which changes the plate by +0.05 g and +9 s.

## Assembly (tool-free, about a minute)

1. Put the base frame on the table. Hold the platform frame (logo up) over it, about 10 mm higher than its final height, so the two arms cross.
2. Slide the HangerLink in from the front. Its neck passes through both open keyhole slots at once. Lower the platform: the upper T-head drops into the base hub pocket, the lower T-head into the platform hub pocket, and the platform now hangs on the hanger.
3. For each SpringLink: slide the lower neck into a base rim notch, with the head in the pocket on the underside. Pull the upper head up about 7 mm (≈ 9–11 N), slide it into the matching platform notch and let go. The preload snaps it into its recess.
4. Done. To take it apart, reverse the steps. Nothing is glued or deformed for good.

I checked this sequence for collisions in CAD. With the platform lifted 9–10 mm, the frames keep ≥ 13.4 mm of clearance. The hanger slides through both keyhole slots without touching either frame, with 0 mm³ of overlap at every step.

## Challenges I ran into

* **Stability without strings.** A rigid hanger alone behaves like a pendulum and tips over. A springs-only version sags under load. The answer was to split the jobs: a rigid link carries the load, and compliant links only stabilise. The springs are sized so their preload is never lost, whether from print tolerance or from the frames flexing under load.
* **A spring that prints reliably.** The bellows needed walls that are a whole number of extrusion widths, bridges short enough to print cleanly, and a stress at maximum stretch well below yield.
* **Fillets on 45° intersecting geometry.** The geometry kernel rejects some fillet combinations. I reordered the feature tree so the dress-up features only see simple edges, and checked every fillet before committing it.
* **Meshing real CAD for FEA.** The 0.5 mm bed chamfer and the engraved logo gave the mesher tiny, badly shaped faces. I meshed the feature just before them in the tree, because neither carries load.
* **A peak that would not converge.** The first frame FEA gave a different peak at the knee for every mesh size. Instead of chasing it with finer meshes, I recognised a sharp-corner singularity, changed the geometry and compared both revisions on the same mesh size.
* **Zero supports.** Every overhang had to be designed as either 45° or a short bridge.

## Accomplishments that I'm proud of

* A tensegrity table with **no string at all**. Everything is printed, and it clips together by hand.
* **One frame design used twice**, and the whole build fits on **one plate** with no supports.
* A parametric model, driven by a 22-value table, with an interference-checked assembly and a collision-checked assembly sequence.
* Hand calcs **checked by FEA**: the spring formula matched within 1.5 %, and the FEA found the one hot spot the hand calc had missed.
* A full design loop: **CAD → FEA → redesign → FEA again**. One new parameter cut the knee peak by 24 % for 0.05 g of plastic.

## What I learned

Tension structures reward precision. The trick that makes LEVITAS work is to let the stiff part carry the load and the compliant part absorb the error. The FEA was most useful where it disagreed with me. It showed that the platform sinks almost a millimetre under load, and that is the reason the springs need a full 2.5 mm of preload. It also taught me to read a stress map like a printer does: for an FDM part the question is not only "how high is the peak?" but "does it pull the layers apart?". The knee peak turned out to be compression, and the real cross-layer limit sits much further away.

## What's next

* Print a tolerance coupon to fine-tune `clr` per printer, measure the real spring rate with a luggage scale, then load-test to failure and check the predicted order: lean at ≈ 7–8 kg, layers at ≈ 18 kg.
* A scaled-up side-table version, made by changing the parameter sheet, with a 4-spring variant for heavier loads.
* TPU springs for a softer, "bouncier" float.

## Built with

`FreeCAD` · `Gmsh` · `CalculiX` · `Blender` · `PrusaSlicer` · `PETG`

## Files

| Folder | Contents |
|---|---|
| `CAD/` | `Levitas.FCStd` (native parametric model), STEP + STL for every part (`Frame_x2`, `HangerLink_x1`, `SpringLink_x3`), `Levitas_Assembly.step`, `build_levitas.py` (FreeCAD build + QA script), feature-tree and parameter-sheet screenshots |
| `FEA/` | `fea_levitas.py` (Gmsh + CalculiX pipeline), `fea_knee_compare.py` (Rev A vs Rev B at the knee, hub and root), `recolor_sz.py` (layer-stress colour map) and `fea_results.json` (all results, including the limit estimates) |
| `Slicer/` | `.3mf` project (Rev B), sliced-plate screenshot, layer previews (gyroid + bridges, perimeters) |
| `Renders/` | hero, side (floating gap), top ¾, in use, exploded, cross-section, spring-link detail, FEA stress maps of the spring and the frame, force-flow diagram, stress across the layers, knee Rev A vs Rev B, turntable GIF |
| `Video/` | `LEVITAS_pitch_video.mp4`, a walkthrough under 60 s (turntable, assembly animation, force flow, FEA, slicer, CAD) |
