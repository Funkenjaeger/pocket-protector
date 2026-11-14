
# ---- elspi-hmi-enclosure-v2: Tray, rework (run once per GROUP) ----
# Two sketches on XY. "tray plan" makes the body; "deck plan" holds every deck feature. They are
# separate because the deck geometry would split the pocket profile the body's cut uses.
BOSSES = [(4.65, 137.5), (229.2, 136.4), (228.85, 3.8), (3.96, 4.85)]     # measured, panel M3 bosses
SPK = [(59.05, 123.9), (176.5, 121.75)]                                   # measured speaker centers
BOSS_TOP = "12.2 mm"                                                      # measured boss tops
SLOTS = (16.0, 22.0, 24.0, 22.0, 16.0)
SLOT_PITCH = 3.5
POCKET = (PANEL[0] - 0.4, PANEL[1] - 0.4, PANEL[2] + 0.4, PANEL[3] + 0.4)
CUT = (55.0, 17.5, 177.0, 96.5)


def tray_comp(des):
    return des.allComponents.itemByName("Tray")


def g_body(des):
    occ = des.rootComponent.occurrences.addNewComponent(adsk.core.Matrix3D.create())
    T = occ.component
    T.name = "Tray"
    sk = new_sketch(T, T.xYConstructionPlane, "tray plan")
    panel = construct(project(sk, rect_lines_in(skel(), *PANEL)))
    offset(sk, panel, (300, 200), 0.4, expr="clr")                     # pocket: panel + clearance
    offset(sk, panel, (300, 200), 2.8, expr="clr + wallT")             # outside: + wall
    f = extrude(T, profiles_all(sk), OP.NewBodyFeatureOperation, "tray block", DECK_TOP)
    tray = f.bodies.item(0)
    tray.name = "Tray"
    extrude(T, profile_at(sk, 117.1, 70.95), OP.CutFeatureOperation, "panel pocket", DECK_BOT, bodies=[tray])
    return 4


def g_deck(des):
    T = tray_comp(des)
    tray = T.bRepBodies.itemByName("Tray")
    gc = None
    sk = new_sketch(T, T.xYConstructionPlane, "deck plan")
    gc = sk.geometricConstraints
    D = sk.sketchDimensions
    V, H = DO.VerticalDimensionOrientation, DO.HorizontalDimensionOrientation
    pocket = construct(project(sk, rect_lines_in(T.sketches.itemByName("tray plan"), *POCKET)))
    pl, pr = line_at(pocket, x=POCKET[0]), line_at(pocket, x=POCKET[2])
    pb, pt = line_at(pocket, y=POCKET[1]), line_at(pocket, y=POCKET[3])
    # stack cutout and the deck-to-box screw holes (screw points shared with the box, from the skeleton)
    cut = rect(sk, CUT[:2], CUT[2:])
    cl, cr = cut["sides"]["y"], line_at([cut["lines"].item(i) for i in range(4)], x=CUT[2])
    circles_on(sk, project(sk, [skel_point(*p) for p in SCREWS]), 3.4, "m3Clear")
    # pillars onto the panel bosses, with their screw holes
    bosses = [point(sk, x, y) for x, y in BOSSES]
    circles_on(sk, bosses, 8.0)
    circles_on(sk, bosses, 3.4, "m3Clear")
    # speaker grills: slots centered on each speaker's vertical axis
    slot_pts = []
    h0 = None
    for cx, cy in SPK:
        s = point(sk, cx, cy)
        ax = sk.sketchCurves.sketchLines.addByTwoPoints(to_sk(sk, cx, cy - 12), to_sk(sk, cx, cy + 12))
        ax.isConstruction = True
        gc.addVertical(ax)
        gc.addMidPoint(s, ax)
        D.addDistanceDimension(ax.startSketchPoint, ax.endSketchPoint, V, to_sk(sk, cx + 3, cy))
        for i, L in enumerate(SLOTS):
            yc = cy + (i - 2) * SLOT_PITCH
            if yc - 1.0 < BOX[3] + 1.5:          # keep slots clear of the box wall
                continue
            r = rect(sk, (cx - L / 2, yc - 1), (cx + L / 2, yc + 1), locate=False,
                     dims=("x", "y") if h0 is None else ("x",), size={"x": "%g mm" % L, "y": "2 mm"})
            if h0 is None:
                h0 = r["sides"]["y"]
            else:
                gc.addEqual(h0, r["sides"]["y"])
            m = sk.sketchPoints.add(to_sk(sk, cx, yc - 1))
            gc.addMidPoint(m, r["sides"]["x"])
            gc.addCoincident(m, ax)
            D.addDistanceDimension(s, m, V, to_sk(sk, cx + 14, yc))
            slot_pts.append((cx, yc))
    # ribs under the deck, ending on the pocket walls and the cutout edges
    rib_boxes = []
    for y in (20.0, 45.0, 95.0):                                   # left strip, wall to cutout
        r = rect(sk, (POCKET[0], y - 1), (CUT[0], y + 1), dims=("y",), size={"y": "ribT"}, locate=False)
        rib_boxes.append(((POCKET[0], y - 1), (CUT[0], y + 1)))
        on(sk, r["ll"], pl)
        on(sk, r["lr"], cl)
        D.addDistanceDimension(sk.originPoint, r["ll"], V, to_sk(sk, 10, y))
    for y in (20.0, 45.0, 75.0, 100.0):                            # right strip, cutout to wall
        r = rect(sk, (CUT[2], y - 1), (POCKET[2], y + 1), dims=("y",), size={"y": "ribT"}, locate=False)
        rib_boxes.append(((CUT[2], y - 1), (POCKET[2], y + 1)))
        on(sk, r["ll"], cr)
        on(sk, r["lr"], pr)
        D.addDistanceDimension(sk.originPoint, r["ll"], V, to_sk(sk, 200, y))
    for x in (20.0, 35.0, 205.0, 220.0):                           # top strip, full height outside the box
        r = rect(sk, (x - 1, POCKET[1]), (x + 1, POCKET[3]), dims=("x",), size={"x": "ribT"}, locate=False)
        rib_boxes.append(((x - 1, POCKET[1]), (x + 1, POCKET[3])))
        on(sk, r["ll"], pb)
        on(sk, r["ul"], pt)
        D.addDistanceDimension(sk.originPoint, r["ll"], H, to_sk(sk, x, -6))
    for x in (110.0, 125.0):                                       # above the box, to the top wall
        r = rect(sk, (x - 1, 100.0), (x + 1, POCKET[3]), dims=("x",), size={"x": "ribT"})
        rib_boxes.append(((x - 1, 100.0), (x + 1, POCKET[3])))
        on(sk, r["ul"], pt)
    rect(sk, (-2.3, 60.0), (-1.0, 78.0))                          # relief for the panel's -X edge connector
    sk.isComputeDeferred = False

    openings = [profile_at(sk, 116, 57)] + [profile_at(sk, *p) for p in SCREWS] + [profile_at(sk, *p) for p in slot_pts]
    pillars = [profile_at(sk, x + 3, y) for x, y in BOSSES] + [profile_at(sk, x, y) for x, y in BOSSES]
    holes = [profile_at(sk, x, y) for x, y in BOSSES]
    relief = profile_at(sk, -1.65, 69.0)
    def inside(p):     # a rib piece lies inside one rib rectangle; the cells ribs enclose do not
        bb = p.boundingBox
        return any(cm(a[0]) - TOL <= bb.minPoint.x and bb.maxPoint.x <= cm(b[0]) + TOL and
                   cm(a[1]) - TOL <= bb.minPoint.y and bb.maxPoint.y <= cm(b[1]) + TOL for a, b in rib_boxes)
    ribs = [p for p in sk.profiles if inside(p)]
    log("deck plan profiles: %d openings, %d pillar, %d rib, 1 relief (of %d)" % (
        len(openings), len(pillars), len(ribs), sk.profiles.count))
    extrude(T, openings, OP.CutFeatureOperation, "stack cutout, box screw holes, speaker grills", "deckT",
            start=DECK_BOT, bodies=[tray])
    extrude(T, pillars, OP.JoinFeatureOperation, "boss pillars", "%s - %s" % (DECK_BOT, BOSS_TOP),
            start=BOSS_TOP, bodies=[tray])
    extrude(T, holes, OP.CutFeatureOperation, "boss screw holes", "%s - %s" % (DECK_TOP, BOSS_TOP),
            start=BOSS_TOP, bodies=[tray])
    extrude(T, ribs, OP.JoinFeatureOperation, "deck ribs", "ribDepth", start=DECK_BOT, direction=NEG,
            bodies=[tray])
    extrude(T, relief, OP.CutFeatureOperation, "connector relief", "8 mm", start="8 mm", bodies=[tray])
    return 6


def g_intake(des):
    T = tray_comp(des)
    tray = T.bRepBodies.itemByName("Tray")
    face = tag(extreme_face(tray, (0, -1, 0)), "trayWall-Y")
    y = face.pointOnFace.y * 10
    sk = new_sketch(T, face, "intake slot")
    rect(sk, (62 - 1.25, y, 10), (62 + 1.25, y, 16), size={"x": "ventW", "z": "6 mm"})
    seed = extrude(T, profiles_smallest(sk, 1), OP.CutFeatureOperation, "intake slot", "2 * wallT + 1 mm",
                   symmetric=True, bodies=[tray])
    pattern(T, [seed], T.xConstructionAxis, 19, "ventPitch", "intake slots")
    return 3


def g_finish(des):
    T = tray_comp(des)
    tray = T.bRepBodies.itemByName("Tray")
    rim = extreme_face(tray, (0, 0, -1))
    fillet(T, [(vertical_corner_edges(tray), "cornerR"), (loop_edges(rim, True), "1 mm")], "tray fillets")
    tray = T.bRepBodies.itemByName("Tray")
    top = extreme_face(tray, (0, 0, 1))
    rim = extreme_face(tray, (0, 0, -1))
    chamfer(T, [(loop_edges(top, True), "edgeCh"), (loop_edges(rim, False), "0.5 mm")], "tray chamfers")
    return 2


GROUPS = {
    "body": ("Tray: body", g_body),
    "deck": ("Tray: deck (openings, grills, pillars, ribs, relief)", g_deck),
    "intake": ("Tray: intake vents", g_intake),
    "finish": ("Tray: edge finish", g_finish),
}
ALLOW = {"body": ("Pi stack", "HDMI adapter", "edge part -X")}


def build():
    des = open_design(DOC)
    title, fn = GROUPS[GROUP]
    tl = des.timeline
    last = tl.item(tl.count - 1)
    if last.isGroup and last.name == title:      # redo of the last group (reason logged by the caller)
        last.deleteMe(True)
        log("redo: deleted the previous %r group" % title)
    first = des.timeline.count
    budget = fn(des)
    refs = list(des.allComponents.itemByName("Reference (not printed)").bRepBodies)
    tray = tray_comp(des).bRepBodies.itemByName("Tray")
    gate(des, DOC, first, budget, printed=[tray], refs=refs, allow=ALLOW.get(GROUP, ()))
    group(des, first, title)
    log("Tray volume %.3f cm3 (reference build: 103.087)" % tray.volume)
    app.activeDocument.save(title)
    log("saved: %s" % title)


def run(_context: str):
    main(build)
