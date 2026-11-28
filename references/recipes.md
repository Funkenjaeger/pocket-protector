# Recipes

Short patterns for the sketches and scripts most builds need, written with
`lib/fusion_helpers.py`. Coordinates are model mm; each recipe states the intent
it encodes. Names (`panelW`, `"Tray"`) are placeholders.

## A group script

Every group is one script built around `build_group`. Rerunning it straight
after a build replaces that group; a failed check stops the run, and Fusion
undoes it as one step (observed). A script that edits an existing sketch
appends it to `EDITED_SKETCHES` so the gate checks it.

```python
DOC = "my-design"

def g_shell(des):
    # ... sketches and features for this group ...
    return 5                                  # timeline item budget

def build():
    build_group(DOC, "Box: shell", g_shell, printed=("Box", "Lid"), refs=("Reference (not printed)",))

def run(_context: str):
    main(build)
```

Run it with `tools/fx.py build box.py`. When several part scripts share lookups,
put them in one file and add `--pre common.py`. When one script holds several
groups, select one with `--group NAME`: the script reads `GROUP` and picks its
function from a dict.

## The skeleton

Shared inputs only. The measured outline is centered on a measured point, a
placement is a rectangle located from that point, and points two parts both use
are an offset of that rectangle.

```python
ensure_params(des, [("panelW", "236 mm", "measured"), ("panelH", "144 mm", "measured")])
sk = new_sketch(root, root.xYConstructionPlane, "layout")
C = point(sk, 117.1, 70.95, names=("pcX", "pcY"))
rect(sk, (-0.9, -1.05), (235.1, 142.95), construction=True, center=C, size={"x": "panelW", "y": "panelH"})
box = rect(sk, (52, 0), (180, 114), construction=True, ref=C, names={"x": "boxW", "y": "boxH", "h": "boxDX", "v": "boxDY"})
offset(sk, [box["lines"].item(i) for i in range(4)], (116, 57), 6.0, construction=True, name="screwInset")
```

## A part outline from the skeleton

Project the skeleton rectangle and derive the walls with offsets that carry the
expressions. Clearances and walls are never redrawn as new rectangles.

```python
sk = new_sketch(T, T.xYConstructionPlane, "tray plan")
panel = construct(project(sk, rect_lines_in(sketch_named("layout"), *PANEL)))
offset(sk, panel, (300, 200), 0.4, expr="clr")             # pocket
offset(sk, panel, (300, 200), 2.8, expr="clr + wallT")     # outside
f = extrude(T, profiles_all(sk), OP.NewBodyFeatureOperation, "tray block", "deckTop")
extrude(T, profile_at(sk, 117.1, 70.95), OP.CutFeatureOperation, "pocket", "deckBot", bodies=[f.bodies.item(0)])
```

## Holes and columns on shared points

Project the skeleton points. Columns are circles on them: `circles_on` gives
each circle its own center held by a Coincident constraint (a circle drawn with
the projected point as its center stops following the skeleton). Fastener and
insert holes are Hole features at the same points.

```python
pts = project(sk, [point_in(sketch_named("layout"), x, y) for x, y in SCREWS])
circles_on(sk, pts, 10.0)                                   # columns, extruded with the walls
hole(B, pts, "m3Insert", "6 mm", "corner M3 inserts")       # flip=True drills the other way
```

## Walls by Shell, pairs by Mirror

```python
top = face_by_role("boxTop", box)          # tagged when the block was made
shell(B, [top], "boxWallT", "box shell")
mirror(B, [boss], B.yZConstructionPlane, "boss mirror")
```

## A square centered on a rectangle

A construction diagonal with a MidPoint constraint gives the rectangle's center.
The square takes one size dimension plus Equal, with no position dimensions.

```python
ll, lr, ur, ul = rect_corner_points(outline)
diag = sk.sketchCurves.sketchLines.addByTwoPoints(to_sk(sk, *A), to_sk(sk, *B))
diag.isConstruction = True
sk.geometricConstraints.addCoincident(diag.startSketchPoint, ll)
sk.geometricConstraints.addCoincident(diag.endSketchPoint, ur)
c = sk.sketchPoints.add(to_sk(sk, *MID))
sk.geometricConstraints.addMidPoint(c, diag)
sq = rect(sk, A2, B2, construction=True, center=c, dims=("x",), size={"x": "vesaPitch"})
sk.geometricConstraints.addEqual(sq["sides"]["x"], sq["sides"]["y"])
circles_on(sk, [sq["ll"], sq["lr"], sq["ur"], sq["ul"]], 5.6, "m4Insert")
```

## A row of slots through a wall

Sketch one seed slot on the wall face, found by its outward normal and tagged
with a role. Cut it through and pattern the cut. Take the seed with
`profiles_smallest`, because a face sketch also carries the face's own edges.

```python
face = tag(extreme_face(box, (0, -1, 0)), "boxWall-Y")   # later scripts: face_by_role("boxWall-Y", box)
y = face.pointOnFace.y * 10
sk = new_sketch(B, face, "vent slot -Y")
rect(sk, (66.75, y, 23), (69.25, y, 45), size={"x": "ventW", "z": "22 mm"})
seed = extrude(B, profiles_smallest(sk, 1), OP.CutFeatureOperation, "vent slot -Y", "2 * wallT + 1 mm",
               symmetric=True, bodies=[box])
pattern(B, [seed], B.xConstructionAxis, 17, "ventPitch", "vent slots -Y")
```

## Ribs and reliefs that end on walls

Tie a feature that serves a wall to that wall's line, never to the origin. Then
it moves when the wall moves. Each rib gets only its thickness dimension, and
Coincident constraints set its length. Pick rib profiles by containment, since
crossing ribs also enclose cells.

```python
pl, pb = line_at(pocket, x=POCKET[0]), line_at(pocket, y=POCKET[1])
r = rect(sk, (POCKET[0], 19), (CUT[0], 21), dims=("y",), size={"y": "ribT"}, locate=False)
on(sk, r["ll"], pl)
on(sk, r["lr"], cut_left)
sk.sketchDimensions.addDistanceDimension(pb.startSketchPoint, r["ll"], DO.VerticalDimensionOrientation, to_sk(sk, 10, 20))
```

## Finish

Cosmetic fillets and chamfers after the cuts, larger radii first, grouped by
size, with edges taken from faces found by role or by direction. Corner rounds
the walls must follow go before the Shell.

```python
fillet(T, [(vertical_corner_edges(tray), "cornerR"), (loop_edges(extreme_face(tray, (0, 0, -1)), True), "1 mm")],
       "tray fillets")
tray = T.bRepBodies.itemByName("Tray")
chamfer(T, [(loop_edges(extreme_face(tray, (0, 0, 1)), True), "edgeCh")], "tray chamfers")
```

## Assembly paths

Each plan Assembly line becomes a `paths` entry: the part, the way it travels
going in (`"+Y"` or a vector), and optionally how far out to start (mm; the
default is clear of everything ahead of it). The gate backs each part out in
steps, checks every step for interference with the references and the other
printed parts, restores it, and fails on the first blocking step.

```python
build_group(DOC, "Tray: ribs", g_ribs, printed=("Tray", "Rail L", "Rail R"), refs=("Rack (not printed)",),
            paths=[("Tray", "+Y"), ("Rail L", "-Z"), ("Rail R", "-Z")])
path_check(des, ["Tray"], "+Y", step=1.0, refs=("Rack (not printed)",), printed=("Rail L",))   # on its own
```

The step must be thinner than the thinnest wall that crosses the path plus the
thinnest obstacle along it, or the check steps over the clash (default 2 mm;
each stop with a body nearby is one `analyzeInterference`). Hits are matched by
body name, so a moving part's bodies need names no other body uses. A part
held by a joint or ground does not move and the check reports UNKNOWN.

A screw that must be driven: add a driver envelope component (a cylinder of
the driver's diameter and length, standing on the screw head along its axis)
and give it a path along the axis. Seated it shows whether the driver fits,
and backed out whether it gets there.

`tests/path_check_test.py` is the negative test: a tray whose rib sits behind
a post passes the seated check, and must block when it goes in from the front
and pass when it drops in from above. It builds its own unsaved design and
closes it; run it with `tools/fx.py build tests/path_check_test.py` after any
change to `path_check`.

## Flex test, units, tidy

```python
flex_test(DOC, [("panelW", "240 mm"), ("wallT", "3 mm"), ("vesaPitch", "75 mm", None)], printed=("Tray", "Box"))
mm_units(des, check=("Tray", "Box"))      # after a design that started in inches
hide_sketches_and_fit(des)                # before screenshots
drop_last_group(DOC, "Box: vents")        # undo a group built out of order
```

`flex_test` never saves. Each nudge runs up, then the same step down (a third
value sets the down value; `None` skips it when the mirrored value is not a
real size), then all together. It raises when a nudge leaves anything
unhealthy, under-constrained, stale, interfering or split into extra bodies,
when a nudge changes no printed body, or when the design does not come back.
Both are judged by a Boolean difference both ways against a copy of each
printed body taken before the first nudge (over 1e-7 cm3 is a change), so a
nudge that only translates a hole counts, and volume jitter between recomputes
does not fail the restore. Each line prints the volumes and the parts that
changed. Reference bodies join the interference check only with
`with_refs=True`: a nudged measured size meets a fixed scan by construction.
