
# ---- elspi-hmi-enclosure-v2: PiBox, rework (run once per GROUP) ----
# Two sketches on XY: "box plan" (outline, wall offset, columns, inserts) and "VESA". VESA is separate
# because its bosses cross the inner wall line and would split the hollow's profile.
VESA_PTS = [(66, 7), (166, 7), (166, 107), (66, 107)]


def box_comp(des):
    return des.allComponents.itemByName("PiBox")


def g_shell(des):
    occ = des.rootComponent.occurrences.addNewComponent(adsk.core.Matrix3D.create())
    B = occ.component
    B.name = "PiBox"
    sk = new_sketch(B, B.xYConstructionPlane, "box plan")
    outline = construct(project(sk, rect_lines_in(skel(), *BOX)), False)
    offset(sk, outline, (116, 57), 2.4, expr="boxWallT")                 # inside of the wall
    pts = project(sk, [skel_point(x, y) for x, y in SCREWS])
    circles_on(sk, pts, 10.0)
    circles_on(sk, pts, 5.0, "m3Insert")
    f = extrude(B, profiles_all(sk), OP.NewBodyFeatureOperation, "box block", "%s - %s" % (BOX_TOP, DECK_TOP),
                start=DECK_TOP)
    box = f.bodies.item(0)
    box.name = "PiBox"
    extrude(B, profile_at(sk, 116, 57), OP.CutFeatureOperation, "box hollow (columns stay)",
            "%s - %s" % (BOX_IN, DECK_TOP), start=DECK_TOP, bodies=[box])
    extrude(B, [profile_at(sk, x, y) for x, y in SCREWS], OP.CutFeatureOperation, "corner M3 inserts", "6 mm",
            start=DECK_TOP, bodies=[box])
    return 5


def g_vesa(des):
    B = box_comp(des)
    box = B.bRepBodies.itemByName("PiBox")
    sk = new_sketch(B, B.xYConstructionPlane, "VESA")
    gc = sk.geometricConstraints
    outline = construct(project(sk, rect_lines_in(skel(), *BOX)))
    ll, lr, ur, ul = rect_corner_points(outline)
    diag = sk.sketchCurves.sketchLines.addByTwoPoints(to_sk(sk, BOX[0], BOX[1]), to_sk(sk, BOX[2], BOX[3]))
    diag.isConstruction = True
    gc.addCoincident(diag.startSketchPoint, ll)
    gc.addCoincident(diag.endSketchPoint, ur)
    c = sk.sketchPoints.add(to_sk(sk, 116, 57))
    gc.addMidPoint(c, diag)                                            # box center
    sq = rect(sk, VESA_PTS[0], VESA_PTS[2], construction=True, center=c, dims=("x",), size={"x": "vesaPitch"})
    gc.addEqual(sq["sides"]["x"], sq["sides"]["y"])                    # square
    corners = [sq["ll"], sq["lr"], sq["ur"], sq["ul"]]
    circles_on(sk, corners, 10.0)
    circles_on(sk, corners, 5.6, "m4Insert")
    extrude(B, profiles_all(sk), OP.JoinFeatureOperation, "VESA bosses", "6 mm", start=BOX_IN, direction=NEG,
            bodies=[box])
    extrude(B, [profile_at(sk, x, y) for x, y in VESA_PTS], OP.CutFeatureOperation, "VESA M4 inserts", "9 mm",
            start=BOX_TOP, direction=NEG, bodies=[box])
    return 3


def g_window(des):
    """One sketch on the +X wall holds both things on that face: the plug window and the seed of the
    +X vent row (cut and patterned in the vents group)."""
    B = box_comp(des)
    box = B.bRepBodies.itemByName("PiBox")
    face = tag(extreme_face(box, (1, 0, 0)), "boxWall+X")
    x = face.pointOnFace.x * 10
    sk = new_sketch(B, face, "+X wall")
    rect(sk, (x, 43.25, 32), (x, 64.25, 50), size={"y": "21 mm", "z": "18 mm"})
    rect(sk, (x, 72 - 1.25, 24), (x, 72 + 1.25, 48), size={"y": "ventW", "z": "24 mm"})
    window = [p for p in profiles_smallest(sk, 2)][1]                 # the slot is the smallest, the window next
    extrude(B, window, OP.CutFeatureOperation, "plug window", "2 * boxWallT + 1 mm", symmetric=True, bodies=[box])
    return 2


def g_vents(des):
    B = box_comp(des)
    walls = [  # role, outward normal, seed corners (mm), size, axis, count
        ("boxWall-Y", (0, -1, 0), lambda c: ((68 - 1.25, c, 23), (68 + 1.25, c, 45)), {"x": "ventW", "z": "22 mm"},
         B.xConstructionAxis, 17),
        ("boxWall-X", (-1, 0, 0), lambda c: ((c, 62 - 1.25, 24), (c, 62 + 1.25, 48)), {"y": "ventW", "z": "24 mm"},
         B.yConstructionAxis, 7),
    ]
    for role, n, corners, size, axis, count in walls:
        box = B.bRepBodies.itemByName("PiBox")
        face = tag(extreme_face(box, n), role)
        p = face.pointOnFace
        c = (p.x if n[0] else p.y) * 10
        sk = new_sketch(B, face, "vent slot " + role[-2:])
        a, b = corners(c)
        rect(sk, a, b, size=size)
        seed = extrude(B, profiles_smallest(sk, 1), OP.CutFeatureOperation, "vent slot " + role[-2:],
                       "2 * boxWallT + 1 mm", symmetric=True, bodies=[box])
        pattern(B, [seed], axis, count, "ventPitch", "vent slots " + role[-2:])
    box = B.bRepBodies.itemByName("PiBox")
    sk = B.sketches.itemByName("+X wall")                               # seed drawn with the plug window
    seed = extrude(B, profiles_smallest(sk, 1), OP.CutFeatureOperation, "vent slot +X", "2 * boxWallT + 1 mm",
                   symmetric=True, bodies=[box])
    pattern(B, [seed], B.yConstructionAxis, 6, "ventPitch", "vent slots +X")
    return 8


def g_finish(des):
    B = box_comp(des)
    box = B.bRepBodies.itemByName("PiBox")
    fillet(B, [(vertical_corner_edges(box), "cornerR")], "box corner fillets")
    box = B.bRepBodies.itemByName("PiBox")
    chamfer(B, [(loop_edges(extreme_face(box, (0, 0, 1)), True), "edgeCh")], "box bed chamfer")
    return 2


GROUPS = {
    "shell": ("PiBox: shell, columns, M3 inserts", g_shell),
    "vesa": ("PiBox: VESA bosses and M4 inserts", g_vesa),
    "window": ("PiBox: plug window", g_window),
    "vents": ("PiBox: vents", g_vents),
    "finish": ("PiBox: edge finish", g_finish),
}


def build():
    des = open_design(DOC)
    title, fn = GROUPS[GROUP]
    tl = des.timeline
    last = tl.item(tl.count - 1)
    if last.isGroup and last.name == title:      # redo of the last group
        last.deleteMe(True)
        log("redo: deleted the previous %r group" % title)
    first = des.timeline.count
    budget = fn(des)
    refs = list(des.allComponents.itemByName("Reference (not printed)").bRepBodies)
    box = box_comp(des).bRepBodies.itemByName("PiBox")
    tray = des.allComponents.itemByName("Tray").bRepBodies.itemByName("Tray")
    gate(des, DOC, first, budget, printed=[box, tray], refs=refs, allow=ALLOW.get(GROUP, ()))
    group(des, first, title)
    log("PiBox volume %.3f cm3 (reference build: 98.951)" % box.volume)
    app.activeDocument.save(title)
    log("saved: %s" % title)


ALLOW = {  # the plug passes through the +X wall until the window group cuts it
    "shell": ("terminal plug",),
    "vesa": ("terminal plug",),
}


def run(_context: str):
    main(build)
