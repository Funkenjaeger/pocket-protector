"""fusion_helpers: prepended to every Fusion build script (see ../SKILL.md).

A build script defines DOC (the design's name), then calls these. Every helper works in mm
and model coordinates; the API's cm and sketch space stay inside this file. gate() raises,
so a script that fails a check leaves nothing behind (one fusion_mcp_execute = one undo step).
"""
import re
import traceback

import adsk.core
import adsk.fusion

app = adsk.core.Application.get()
VI = adsk.core.ValueInput
OP = adsk.fusion.FeatureOperations
DO = adsk.fusion.DimensionOrientations
OK = adsk.fusion.FeatureHealthStates.HealthyFeatureHealthState
POS = adsk.fusion.ExtentDirections.PositiveExtentDirection
NEG = adsk.fusion.ExtentDirections.NegativeExtentDirection
MADE_SKETCHES = []          # every sketch this script made; gate() checks each one
EDITED_SKETCHES = []        # existing sketches this script changed: append them; gate() checks these too
LOG = []


def cm(v):
    return v / 10.0


def P(x, y, z=0.0):
    return adsk.core.Point3D.create(cm(x), cm(y), cm(z))


def log(*a):
    LOG.append(" ".join(str(x) for x in a))


# ---------------------------------------------------------------- document

def doc_is(d, name):
    return d.name == name or d.name.startswith(name + " v")


def open_design(name):
    """Activate the open document called `name` and return its Design; refuse anything else."""
    for i in range(app.documents.count):
        d = app.documents.item(i)
        if doc_is(d, name):
            d.activate()
            break
    d = app.activeDocument
    if not doc_is(d, name):
        raise RuntimeError("design %r is not open (active: %r)" % (name, d.name))
    return adsk.fusion.Design.cast(app.activeProduct)


def ensure_params(des, rows):
    """rows: (name, expression, comment). Adds missing user parameters. An existing one is left
    alone (the user may have tuned it); a value that differs from the plan is logged."""
    up = des.userParameters
    for n, e, c in rows:
        p = up.itemByName(n)
        if p is None:
            unit = "mm" if re.search(r"\bmm\b", e) else "deg" if re.search(r"\bdeg\b", e) else ""
            up.add(n, VI.createByString(e), unit, c)
        elif p.expression.replace(" ", "") != e.replace(" ", ""):
            log("parameter %s is %s in the design, %s in the plan: left as is" % (n, p.expression, e))


# ---------------------------------------------------------------- sketches

def new_sketch(comp, plane, name):
    sk = comp.sketches.add(plane)
    sk.name = name
    MADE_SKETCHES.append(sk)
    return sk


def to_sk(sk, x, y, z=0.0, flat=True):
    """Model point (mm) -> sketch-space Point3D, flattened onto the sketch plane."""
    q = sk.modelToSketchSpace(P(x, y, z))
    return adsk.core.Point3D.create(q.x, q.y, 0) if flat else q


def is_xy(sk):
    """True when sketch space is model space shifted only in z (an XY-parallel sketch)."""
    o = sk.sketchToModelSpace(adsk.core.Point3D.create(0, 0, 0))
    ex = sk.sketchToModelSpace(adsk.core.Point3D.create(1, 0, 0))
    ey = sk.sketchToModelSpace(adsk.core.Point3D.create(0, 1, 0))
    return abs(ex.x - o.x - 1) < 1e-9 and abs(ey.y - o.y - 1) < 1e-9 and abs(o.x) < 1e-9 and abs(o.y) < 1e-9


def _txt(p, dx, dy):
    return adsk.core.Point3D.create(p.geometry.x + dx, p.geometry.y + dy, 0)


def name_dim(dim, name):
    if name:
        dim.parameter.name = name
    return dim


def set_expr(dim, expr):
    if expr is not None:
        dim.parameter.expression = expr
    return dim


def model_axis(sk, a, b):
    """Which model axis ('x', 'y' or 'z') the sketch segment a->b (sketch points) runs along."""
    pa, pb = sk.sketchToModelSpace(a.geometry), sk.sketchToModelSpace(b.geometry)
    d = [abs(pb.x - pa.x), abs(pb.y - pa.y), abs(pb.z - pa.z)]
    return "xyz"[d.index(max(d))]


def point(sk, x, y, z=0.0, ref=None, exprs=None, names=None, construction=True):
    """A sketch point at model (x, y, z), located by a horizontal and a vertical dimension from
    `ref` (default: the sketch origin). exprs/names: (horizontal, vertical); exprs only on XY sketches."""
    pt = sk.sketchPoints.add(to_sk(sk, x, y, z))
    ref = ref or sk.originPoint
    d = sk.sketchDimensions
    dh = d.addDistanceDimension(ref, pt, DO.HorizontalDimensionOrientation, _txt(pt, 0.3, -0.6))
    dv = d.addDistanceDimension(ref, pt, DO.VerticalDimensionOrientation, _txt(pt, -0.6, 0.3))
    if exprs:
        assert is_xy(sk), "position expressions need an XY sketch"
        set_expr(dh, exprs[0])
        set_expr(dv, exprs[1])
    if names:
        name_dim(dh, names[0])
        name_dim(dv, names[1])
    return pt


def rect(sk, a, b, size=None, pos=None, names=None, ref=None, construction=False, center=None,
         dims=("x", "y", "z"), locate=True):
    """Rectangle with model corners a and b (mm tuples), with its horizontal/vertical constraints.
      size:   {model axis: expression}, e.g. {"x": "ventW", "z": "22 mm"}
      dims:   model axes that get a size dimension (leave one out when coincidents set that side)
      center: a SketchPoint: the rectangle is centered on it by a construction diagonal's midpoint
              (no position dimensions)
      locate: False = no position dimensions (the caller constrains the corners)
      pos:    (horizontal expr, vertical expr) for the two position dimensions from `ref`
              (default the sketch origin) to the lower-left corner; XY sketches only
      names:  {"x"|"y"|"z"|"h"|"v": model parameter name}
    Returns dict(lines, ll, lr, ur, ul, sides={"x": line, ...}, dims=[...])."""
    lines = sk.sketchCurves.sketchLines.addTwoPointRectangle(to_sk(sk, *a), to_sk(sk, *b))
    gc = sk.geometricConstraints
    for i in range(lines.count):
        ln = lines.item(i)
        ln.isConstruction = construction
        kinds = set(c.objectType for c in ln.geometricConstraints)
        s0, e0 = ln.startSketchPoint.geometry, ln.endSketchPoint.geometry
        if abs(s0.y - e0.y) < 1e-9:
            if adsk.fusion.HorizontalConstraint.classType() not in kinds:
                gc.addHorizontal(ln)
        elif adsk.fusion.VerticalConstraint.classType() not in kinds:
            gc.addVertical(ln)
    ll, lr, ur, ul = rect_corner_points([lines.item(i) for i in range(lines.count)])
    d = sk.sketchDimensions
    size, names = size or {}, names or {}
    out = []
    sides = {}
    for (p, q, orient, tp) in ((ll, lr, DO.HorizontalDimensionOrientation, _txt(ll, 0.4, -0.5)),
                               (ll, ul, DO.VerticalDimensionOrientation, _txt(ll, -0.5, 0.4))):
        ax = model_axis(sk, p, q)
        for i in range(lines.count):
            ln = lines.item(i)
            if set((ln.startSketchPoint.entityToken, ln.endSketchPoint.entityToken)) == set((p.entityToken, q.entityToken)):
                sides[ax] = ln
        if ax in dims:
            dim = d.addDistanceDimension(p, q, orient, tp)
            set_expr(dim, size.get(ax))
            name_dim(dim, names.get(ax))
            out.append(dim)
    if center is not None:
        diag = sk.sketchCurves.sketchLines.addByTwoPoints(ll, ur)
        diag.isConstruction = True
        gc.addMidPoint(center, diag)
    elif locate:
        ref = ref or sk.originPoint
        px = d.addDistanceDimension(ref, ll, DO.HorizontalDimensionOrientation, _txt(ll, 0, -1.0))
        py = d.addDistanceDimension(ref, ll, DO.VerticalDimensionOrientation, _txt(ll, -1.0, 0))
        if pos:
            assert is_xy(sk), "position expressions need an XY sketch"
            set_expr(px, pos[0])
            set_expr(py, pos[1])
        name_dim(px, names.get("h"))
        name_dim(py, names.get("v"))
        out += [px, py]
    return dict(lines=lines, ll=ll, lr=lr, ur=ur, ul=ul, sides=sides, dims=out)


def offset(sk, curves, toward, dist, expr=None, construction=False, name=None):
    """Offset a closed chain of curves by `dist` mm toward model point `toward` (x, y[, z]), with
    GeometricConstraints.createOffsetInput + addOffset2 (Sketch.offset is retired). The offset
    constraint carries its own dimension; expr/name go on it. Returns the new curves."""
    gc = sk.geometricConstraints
    tw = to_sk(sk, *toward)

    def bbox(cs):
        xs, ys = [], []
        for c in cs:
            b = c.boundingBox
            xs += [b.minPoint.x, b.maxPoint.x]
            ys += [b.minPoint.y, b.maxPoint.y]
        return min(xs), min(ys), max(xs), max(ys)

    x0, y0, x1, y1 = bbox(curves)
    inside = x0 < tw.x < x1 and y0 < tw.y < y1
    for sign in (1, -1):
        val = VI.createByString(("-(%s)" % (expr or "%g mm" % dist)) if sign < 0 else (expr or "%g mm" % dist))
        oc = gc.addOffset2(gc.createOffsetInput(list(curves), val))
        if oc is None:
            continue
        res = list(oc.childCurves)
        a0, b0, a1, b1 = bbox(res)
        shrank = (a1 - a0) < (x1 - x0)
        if shrank == inside:
            break
        for c in res:
            c.deleteMe()
        if oc.isValid:
            oc.deleteMe()
    else:
        raise RuntimeError("%s: offset toward %s failed both ways" % (sk.name, toward))
    for c in res:
        c.isConstruction = construction
    if oc.dimension is not None:
        name_dim(oc.dimension, name)
    return res


def on(sk, pt, curve):
    """Point on curve (Coincident)."""
    sk.geometricConstraints.addCoincident(pt, curve)


def circles_on(sk, centers, dia, expr=None, name=None):
    """Circles centered on existing sketch points, each with its own center point held by a
    Coincident constraint, one diameter dimension on the first and Equal constraints on the rest.
    (A circle built with the projected point itself as its center follows the point on screen but
    never rebuilds its profiles, so the features stop following the skeleton.)"""
    cs = []
    for p in centers:
        c = sk.sketchCurves.sketchCircles.addByCenterRadius(p.geometry, cm(dia) / 2)
        sk.geometricConstraints.addCoincident(c.centerSketchPoint, p)
        cs.append(c)
    dd = sk.sketchDimensions.addDiameterDimension(cs[0], _txt(cs[0].centerSketchPoint, 0.6, 0.6))
    set_expr(dd, expr)
    name_dim(dd, name)
    for c in cs[1:]:
        sk.geometricConstraints.addEqual(cs[0], c)
    return cs


def project(sk, entities):
    """Project skeleton entities into sk; returns the projected sketch entities, in order."""
    out = []
    for e in entities:
        r = sk.project(e)
        out += [r.item(i) for i in range(r.count)]
    return out


def rect_corner_points(rect_lines):
    """The four distinct corner SketchPoints of a set of lines, as ll, lr, ur, ul."""
    pts = {}
    for l in rect_lines:
        for sp in (l.startSketchPoint, l.endSketchPoint):
            pts[sp.entityToken] = sp
    pts = list(pts.values())
    ll = min(pts, key=lambda p: p.geometry.x + p.geometry.y)
    ur = max(pts, key=lambda p: p.geometry.x + p.geometry.y)
    lr = max(pts, key=lambda p: p.geometry.x - p.geometry.y)
    ul = min(pts, key=lambda p: p.geometry.x - p.geometry.y)
    return [ll, lr, ur, ul]


def stale_curves(sk):
    """Curves whose own geometry has fallen behind their sketch points: a circle whose center
    point moved (by a projection or a parameter) while the circle did not. Such a sketch keeps its
    old profiles, so every feature built on it silently stops following the skeleton."""
    out = []
    for c in sk.sketchCurves:
        g = c.geometry
        if c.objectType in (adsk.fusion.SketchCircle.classType(), adsk.fusion.SketchArc.classType()):
            pairs = [(g.center, c.centerSketchPoint.geometry)]
        elif c.objectType == adsk.fusion.SketchLine.classType():
            pairs = [(g.startPoint, c.startSketchPoint.geometry), (g.endPoint, c.endSketchPoint.geometry)]
        else:
            continue
        if any(u.distanceTo(v) > 1e-5 for u, v in pairs):
            out.append(c)
    return out


def under_constrained(sk):
    """Names of the entities in sk that are not fully constrained (empty list = fully constrained)."""
    bad = []
    for coll, kind in ((sk.sketchCurves, "curve"), (sk.sketchPoints, "point")):
        for i in range(coll.count):
            e = coll.item(i)
            if e == sk.originPoint:
                continue
            if not e.isFullyConstrained:
                bad.append("%s %d" % (kind, i))
    return bad


# ---------------------------------------------------------------- profiles and features

def profiles_all(sk, exclude=()):
    c = adsk.core.ObjectCollection.create()
    ex = set(id(p) for p in exclude)
    for p in sk.profiles:
        if id(p) not in ex:
            c.add(p)
    return c


def profile_at(sk, x, y):
    """The profile of an XY sketch with the smallest bounding box that holds model point (x, y).
    Right for nested shapes (a pocket inside a wall ring, a hole inside a pillar); ranking by the
    profile's own area would pick the ring, whose box is larger but whose area is smaller."""
    assert is_xy(sk)
    best = None
    for p in sk.profiles:
        bb = p.boundingBox
        if bb.minPoint.x <= cm(x) <= bb.maxPoint.x and bb.minPoint.y <= cm(y) <= bb.maxPoint.y:
            a = (bb.maxPoint.x - bb.minPoint.x) * (bb.maxPoint.y - bb.minPoint.y)
            if best is None or a < best[0]:
                best = (a, p)
    if best is None:
        raise RuntimeError("%s: no profile at (%g, %g)" % (sk.name, x, y))
    return best[1]


def profiles_smallest(sk, n):
    """The n profiles with the smallest bounding boxes. Use on a sketch made on a face: Fusion
    projects the face's edges into it, so profiles_all() would take the whole face."""
    def box(p):
        bb = p.boundingBox
        return (bb.maxPoint.x - bb.minPoint.x) * (bb.maxPoint.y - bb.minPoint.y)
    ps = sorted(list(sk.profiles), key=box)
    if len(ps) < n:
        raise RuntimeError("%s: %d profiles, wanted %d" % (sk.name, len(ps), n))
    return coll(ps[:n])


def coll(items):
    c = adsk.core.ObjectCollection.create()
    for i in items:
        c.add(i)
    return c


def extrude(comp, profs, op, name, dist, start=None, direction=POS, bodies=None, symmetric=False):
    """dist/start: expressions. start = offset of the start from the sketch plane."""
    ex = comp.features.extrudeFeatures
    if not isinstance(profs, adsk.core.ObjectCollection):
        profs = coll(profs if isinstance(profs, (list, tuple)) else [profs])
    inp = ex.createInput(profs, op)
    if symmetric:
        inp.setSymmetricExtent(VI.createByString(dist), True)
    else:
        if start:
            inp.startExtent = adsk.fusion.OffsetStartDefinition.create(VI.createByString(start))
        inp.setOneSideExtent(adsk.fusion.DistanceExtentDefinition.create(VI.createByString(dist)), direction)
    if bodies:
        inp.participantBodies = list(bodies)
    f = ex.add(inp)
    f.name = name
    return f


def pattern(comp, features, axis, count, pitch, name):
    """Rectangular pattern of features along a construction axis; the pattern must run toward
    +axis from the seed (checked from the second element's transform, and flipped if not)."""
    rp = comp.features.rectangularPatternFeatures
    inp = rp.createInput(coll(features), axis, VI.createByString(str(count)), VI.createByString(pitch),
                         adsk.fusion.PatternDistanceType.SpacingPatternDistanceType)
    PC = adsk.fusion.PatternComputeOptions
    inp.patternComputeOption = PC.OptimizedPatternCompute
    f = rp.add(inp)
    f.name = name
    des = adsk.fusion.Design.cast(app.activeProduct)
    for opt in (PC.IdenticalPatternCompute, PC.AdjustPatternCompute):     # fall back when one fails
        des.computeAll()
        if f.healthState == OK:
            break
        f.patternComputeOption = opt
    des.computeAll()
    log("pattern %s: compute %s" % (name, {PC.OptimizedPatternCompute: "Optimized", PC.IdenticalPatternCompute:
                                          "Identical", PC.AdjustPatternCompute: "Adjust"}[f.patternComputeOption]))
    d = axis.geometry.direction
    t = f.patternElements.item(1).transform.translation
    if t.x * d.x + t.y * d.y + t.z * d.z < 0:
        f.distanceOne.expression = "-(%s)" % pitch
    return f


# ---------------------------------------------------------------- faces and edges

def planar_faces(body, normal):
    """Planar faces of body whose outward normal is the unit vector `normal` (tuple)."""
    out = []
    for f in body.faces:
        if f.geometry.objectType != adsk.core.Plane.classType():
            continue
        ok, n = f.evaluator.getNormalAtPoint(f.pointOnFace)
        if ok and abs(n.x - normal[0]) < 1e-6 and abs(n.y - normal[1]) < 1e-6 and abs(n.z - normal[2]) < 1e-6:
            out.append(f)
    return out


def extreme_face(body, normal):
    """The planar face facing `normal` that lies farthest along it (largest area on ties)."""
    fs = planar_faces(body, normal)
    if not fs:
        raise RuntimeError("%s: no planar face facing %s" % (body.name, normal))
    key = lambda f: (round(f.pointOnFace.x * normal[0] + f.pointOnFace.y * normal[1] + f.pointOnFace.z * normal[2], 5), f.area)
    return max(fs, key=key)


def tag(face, role):
    face.attributes.add("pocketprotector", "role", role)
    return face


def face_by_role(role, body=None):
    """The face tagged `role` (on `body` if given), through Design.findAttributes. A consumed
    face's attribute has no parent; those are skipped. Raises unless exactly one is found."""
    des = adsk.fusion.Design.cast(app.activeProduct)
    out = []
    for a in des.findAttributes("pocketprotector", "role"):
        f = a.parent
        if a.value == role and f is not None and (body is None or f.body == body):
            out.append(adsk.fusion.BRepFace.cast(f))
    if len(out) != 1:
        raise RuntimeError("role %r: %d faces" % (role, len(out)))
    return out[0]


def shell(comp, faces, thickness, name, inside=True):
    """Shell removing `faces` (open faces), wall `thickness` (expression), inside by default."""
    sf = comp.features.shellFeatures
    inp = sf.createInput(coll(faces), False)
    if inside:
        inp.insideThickness = VI.createByString(thickness)
    else:
        inp.outsideThickness = VI.createByString(thickness)
    f = sf.add(inp)
    f.name = name
    return f


def mirror(comp, entities, plane, name):
    """Mirror features or bodies across a plane (construction plane or planar face)."""
    mf = comp.features.mirrorFeatures
    f = mf.add(mf.createInput(coll(entities), plane))
    f.name = name
    return f


def hole(comp, points, dia, depth, name, flip=False):
    """Simple Hole feature at sketch points, `dia` and `depth` expressions (depth "through"
    for through-all). Drills against the sketch normal; flip=True reverses it."""
    hf = comp.features.holeFeatures
    inp = hf.createSimpleInput(VI.createByString(dia))
    inp.setPositionBySketchPoints(coll(points))
    if depth == "through":
        inp.setAllExtent(adsk.fusion.ExtentDirections.PositiveExtentDirection)
    else:
        inp.setDistanceExtent(VI.createByString(depth))
    if flip:
        inp.isDefaultDirection = False
    f = hf.add(inp)
    f.name = name
    return f


def loop_edges(face, outer=True):
    r = []
    for lp in face.loops:
        if lp.isOuter == outer:
            r += list(lp.edges)
    return r


def vertical_corner_edges(body):
    """Full-height vertical edges at the body's bounding-box corners (outside corners of a box)."""
    bb = body.boundingBox
    xs, ys = (bb.minPoint.x, bb.maxPoint.x), (bb.minPoint.y, bb.maxPoint.y)
    h = bb.maxPoint.z - bb.minPoint.z
    out = []
    for e in body.edges:
        a, b = e.startVertex.geometry, e.endVertex.geometry
        if abs(abs(b.z - a.z) - h) < 1e-4 and abs(a.x - b.x) < 1e-5 and abs(a.y - b.y) < 1e-5:
            if min(abs(a.x - x) for x in xs) < 1e-4 and min(abs(a.y - y) for y in ys) < 1e-4:
                out.append(e)
    return out


def fillet(comp, sets, name):
    """sets: [(edges, expression), ...] in one fillet feature."""
    ff = comp.features.filletFeatures
    inp = ff.createInput()
    for edges, expr in sets:
        inp.edgeSetInputs.addConstantRadiusEdgeSet(coll(edges), VI.createByString(expr), True)
    f = ff.add(inp)
    f.name = name
    return f


def chamfer(comp, sets, name):
    cf = comp.features.chamferFeatures
    inp = cf.createInput2()
    for edges, expr in sets:
        inp.chamferEdgeSets.addEqualDistanceChamferEdgeSet(coll(edges), VI.createByString(expr), True)
    f = cf.add(inp)
    f.name = name
    return f


# ---------------------------------------------------------------- timeline, checks

def unhealthy(des):
    tl = des.timeline
    return ["%s: %s" % (t.name, (t.errorOrWarningMessage or "")[:90])
            for t in (tl.item(i) for i in range(tl.count)) if not t.isGroup and t.healthState != OK]


def interference(des, printed, refs):
    """Pairs among printed bodies and between printed and reference bodies that overlap."""
    if len(list(printed)) + len(list(refs)) < 2:      # Fusion refuses a one-body interference input
        return []
    ii = des.createInterferenceInput(coll(list(printed) + list(refs)))
    ii.areCoincidentFacesIncluded = False
    names = set(b.name for b in printed)
    hits = []
    for r in des.analyzeInterference(ii):
        a, b = r.entityOne.name, r.entityTwo.name
        if a in names or b in names:
            hits.append("%s x %s: %.4f cm3" % (a, b, r.interferenceBody.volume))
    return hits


def group(des, first, name):
    """Group timeline items first..end into one collapsed group named `name`."""
    tl = des.timeline
    g = tl.timelineGroups.add(first, tl.count - 1)
    g.name = name
    g.isCollapsed = True
    return g


def sketch_report(des):
    """Each component's sketches grouped by plane, with dimension counts; returns the planes
    that carry more than one sketch in one component."""
    shared = []
    for comp in des.allComponents:
        by = {}
        for sk in comp.sketches:
            # a face sketch's referencePlane throws unless the timeline is rolled back: use the
            # sketch's own frame instead (its normal names the plane well enough for this report)
            n = sk.xDirection.crossProduct(sk.yDirection)
            o = sk.origin
            key = "n(%+.0f,%+.0f,%+.0f)@%.1f" % (n.x, n.y, n.z, (o.x * n.x + o.y * n.y + o.z * n.z) * 10)
            by.setdefault(key, []).append("%s (%d dims)" % (sk.name, sk.sketchDimensions.count))
        for key, sks in by.items():
            log("  %-8s %-14s %s" % (comp.name[:8], key, "; ".join(sks)))
            if len(sks) > 1:
                shared.append("%s/%s" % (comp.name, key))
    return shared


DEFAULT_NAME = re.compile(r"^(Sketch|Extrude|Revolve|Sweep|Loft|Fillet|Chamfer|Hole|Shell|Mirror|"
                          r"RectangularPattern|CircularPattern|Combine|Split|Body|Component|Plane|Axis)\d+$")


def gate(des, doc_name, first, budget, printed=(), refs=(), allow=(), edited=()):
    """Raise unless: the right document; every sketch made here (new_sketch) or passed in `edited`
    fully constrained with no stale curves; the timeline healthy; no timeline item made here left
    with a default name; each printed body the only solid body in its component; no interference.
    The item `budget` is advisory: going over is logged, not failed.
    allow: names of reference bodies a later, planned group clears (logged, not failed)."""
    if not doc_is(app.activeDocument, doc_name):
        raise RuntimeError("gate: active document is %r" % app.activeDocument.name)
    des.computeAll()
    errs = []
    for sk in list(MADE_SKETCHES) + [s for s in list(EDITED_SKETCHES) + list(edited) if s not in MADE_SKETCHES]:
        ok = sk.isFullyConstrained
        bad = [] if ok else under_constrained(sk)
        log("sketch %-28s %s" % (sk.name, "fully constrained" if ok else "UNDER-CONSTRAINED: %s" % bad[:6]))
        if not ok:
            errs.append("%s under-constrained (%d entities)" % (sk.name, len(bad)))
        if stale_curves(sk):
            errs.append("%s: %d curves behind their points (stale)" % (sk.name, len(stale_curves(sk))))
    log("sketches by plane:")
    sketch_report(des)
    bad = unhealthy(des)
    if bad:
        errs.append("unhealthy: %s" % bad)
    tl = des.timeline
    unnamed = [tl.item(i).name for i in range(first, tl.count) if DEFAULT_NAME.match(tl.item(i).name or "")]
    if unnamed:
        errs.append("default names left: %s" % unnamed)
    added = tl.count - first
    log("timeline items added: %d (planned %d)%s" % (added, budget, "  OVER PLAN" if added > budget else ""))
    for b in printed:
        solids = [x.name for x in b.parentComponent.bRepBodies if x.isSolid]
        if len(solids) != 1:
            errs.append("%s: %d solid bodies %s, expected one" % (b.parentComponent.name, len(solids), solids))
    if printed:
        hits = interference(des, printed, refs)
        later = [h for h in hits if any(" x %s:" % a in h or h.startswith(a + " x") for a in allow)]
        hits = [h for h in hits if h not in later]
        log("interference: %s" % (hits or "none"))
        if later:
            log("interference cleared by a later group: %s" % later)
        if hits:
            errs.append("interference: %s" % hits)
    if errs:
        raise RuntimeError("GATE FAILED:\n  " + "\n  ".join(errs) + "\n" + "\n".join(LOG))


# ---- lookups: find what an earlier script made, by its model position (mm) ----
TOL = 1e-4                # cm


def near(p, x, y):
    return abs(p.x - cm(x)) < TOL and abs(p.y - cm(y)) < TOL


def sketch_named(name, comp=None):
    """A sketch by name in `comp` (default: the root component), e.g. the skeleton."""
    comp = comp or adsk.fusion.Design.cast(app.activeProduct).rootComponent
    sk = comp.sketches.itemByName(name)
    if sk is None:
        raise RuntimeError("no sketch %r in %s" % (name, comp.name))
    return sk


def rect_lines_in(sketch, x0, y0, x1, y1):
    """The four horizontal/vertical lines of `sketch` forming the rectangle (x0,y0)-(x1,y1)."""
    cs = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    out = []
    for ln in sketch.sketchCurves.sketchLines:
        a, b = ln.startSketchPoint.geometry, ln.endSketchPoint.geometry
        square = abs(a.x - b.x) < TOL or abs(a.y - b.y) < TOL
        if square and any(near(a, *c) for c in cs) and any(near(b, *c) for c in cs):
            out.append(ln)
    if len(out) != 4:
        raise RuntimeError("%s: rectangle (%g,%g)-(%g,%g): found %d lines" % (sketch.name, x0, y0, x1, y1, len(out)))
    return out


def point_in(sketch, x, y):
    """The sketch point of `sketch` at model (x, y)."""
    for p in sketch.sketchPoints:
        if near(p.geometry, x, y):
            return p
    raise RuntimeError("%s: no point at (%g, %g)" % (sketch.name, x, y))


def line_at(lines, x=None, y=None):
    """The vertical line at model x, or the horizontal line at model y, among sketch lines."""
    for ln in lines:
        a, b = ln.startSketchPoint.geometry, ln.endSketchPoint.geometry
        if x is not None and abs(a.x - cm(x)) < TOL and abs(b.x - cm(x)) < TOL:
            return ln
        if y is not None and abs(a.y - cm(y)) < TOL and abs(b.y - cm(y)) < TOL:
            return ln
    raise RuntimeError("no line at x=%s y=%s" % (x, y))


def construct(entities, flag=True):
    for e in entities:
        e.isConstruction = flag
    return entities


def bodies_of(des, comp_names):
    """Every body of the named components; a component not built yet is skipped."""
    out = []
    for n in comp_names:
        c = des.allComponents.itemByName(n)
        if c:
            out += list(c.bRepBodies)
    return out


# ---- whole-script harnesses ----
def build_group(doc, title, fn, printed=(), refs=(), allow=()):
    """The body of a group script: rerunning the last group replaces it; fn(des) builds the
    group's features and returns its item budget; then gate(), group, save. printed and refs
    are component names (printed parts; reference bodies such as envelopes and the scan)."""
    des = open_design(doc)
    tl = des.timeline
    last = tl.item(tl.count - 1)
    if last.isGroup and last.name == title:
        last.deleteMe(True)
        log("redo: deleted the previous %r group" % title)
    first = des.timeline.count
    budget = fn(des)
    pb = bodies_of(des, printed)
    gate(des, doc, first, budget, printed=pb, refs=bodies_of(des, refs), allow=allow)
    group(des, first, title)
    for b in pb:
        log("%s volume %.3f cm3" % (b.name, b.volume))
    app.activeDocument.save(title)
    log("saved: %s" % title)


def drop_last_group(doc, title):
    """Delete the last timeline group if it is `title` (to redo a group built out of order)."""
    des = open_design(doc)
    tl = des.timeline
    last = tl.item(tl.count - 1)
    if not (last.isGroup and last.name == title):
        raise RuntimeError("last item is %r, not %r" % (last.name, title))
    last.deleteMe(True)
    app.activeDocument.save("removed group: " + title)
    log("deleted", title)


def _all_sketches(des):
    return [s for c in des.allComponents for s in c.sketches]


def flex_test(doc, nudges, printed=(), refs=(), with_refs=False):
    """Nudge each (parameter, up[, down]) up, then down (default: the same step the other way;
    None skips it, for a parameter whose mirrored value is not a real size), then all up together;
    recompute; check health, constraints, stale curves and interference among printed parts
    (reference bodies too only if with_refs: a nudged measured size meets a fixed scan by
    construction); and restore. A nudge that changes no printed body's volume or extent drives
    nothing and fails. Never saves; raises on any failure or when the design does not come back."""
    des = open_design(doc)

    def state():
        under = ["%s %d" % (s.name, len(under_constrained(s))) for s in _all_sketches(des) if not s.isFullyConstrained]
        under += ["%s: stale curves" % s.name for s in _all_sketches(des) if stale_curves(s)]
        pb = bodies_of(des, printed)
        rb = bodies_of(des, refs) if with_refs else []
        geo = {b.name: (round(b.volume, 6),) + tuple(round(v, 5) for v in (
            b.boundingBox.minPoint.x, b.boundingBox.minPoint.y, b.boundingBox.minPoint.z,
            b.boundingBox.maxPoint.x, b.boundingBox.maxPoint.y, b.boundingBox.maxPoint.z)) for b in pb}
        for n in printed:
            c = des.allComponents.itemByName(n)
            solids = [b for b in c.bRepBodies if b.isSolid] if c else []
            if len(solids) > 1:
                under.append("%s: %d solid bodies" % (n, len(solids)))
        return dict(bad=unhealthy(des), under=under, hits=interference(des, pb, rb) if pb else [], geo=geo)

    def check(label, base):
        s = state()
        moved = s["geo"] != base["geo"]
        ok = not (s["bad"] or s["under"] or s["hits"]) and moved
        log("%-28s %s  %s%s" % (label, "PASS" if ok else "FAIL", {k: v[0] for k, v in s["geo"].items()},
                                "" if ok else " | %s %s %s%s" % (s["bad"], s["under"], s["hits"],
                                                                 "" if moved else " drives nothing")))
        return ok

    base = state()
    log("as built: %s; unhealthy %s; under %s; hits %s" % (
        {k: v[0] for k, v in base["geo"].items()}, base["bad"] or "none", base["under"] or "none", base["hits"] or "none"))
    fails = []
    olds = {}
    for nudge in nudges:
        name, val = nudge[0], nudge[1]
        p = des.allParameters.itemByName(name)
        if p is None:
            raise RuntimeError("no parameter %r" % name)
        old, ov = p.expression, p.value
        olds[name] = old
        p.expression = val
        des.computeAll()
        if not check("%s %s -> %s" % (name, old, val), base):
            fails.append(name + " up")
        if len(nudge) < 3:
            p.value = 2 * ov - p.value                  # the same step the other way
        elif nudge[2] is not None:
            p.expression = nudge[2]
        if len(nudge) < 3 or nudge[2] is not None:
            des.computeAll()
            if not check("%s %s -> %s (down)" % (name, old, p.expression), base):
                fails.append(name + " down")
        p.expression = old
        des.computeAll()
    for nudge in nudges:
        des.allParameters.itemByName(nudge[0]).expression = nudge[1]
    des.computeAll()
    if not check("all up together", base):
        fails.append("combined")
    for name, old in olds.items():
        des.allParameters.itemByName(name).expression = old
    des.computeAll()
    end = state()
    back = end["geo"] == base["geo"]
    log("restored: %s (matches as built: %s)" % ({k: v[0] for k, v in end["geo"].items()}, back))
    if fails or not back:
        raise RuntimeError("flex test FAILED: %s%s\n%s" % (fails, "" if back else "; not restored", "\n".join(LOG)))
    log("flex test: PASS")


def mm_units(des, check=()):
    """mm display units, and every plain-inch parameter expression rewritten in mm; raises if a
    body in `check` (component names) changes volume."""
    num_in = re.compile(r"^\s*(-?[0-9.]+(?:e-?[0-9]+)?)\s*in\s*$")
    before = {b.name: b.volume for b in bodies_of(des, check)}
    des.fusionUnitsManager.distanceDisplayUnits = adsk.fusion.DistanceUnits.MillimeterDistanceUnits
    n = 0
    for p in des.allParameters:
        m = num_in.match(p.expression)
        if m:
            p.expression = "%.6g mm" % (float(m.group(1)) * 25.4)
            n += 1
    des.computeAll()
    for b in bodies_of(des, check):
        if abs(b.volume - before[b.name]) > 1e-6:
            raise RuntimeError("%s volume moved %.6f -> %.6f" % (b.name, before[b.name], b.volume))
    log("display units mm; %d plain-inch expressions rewritten" % n)


def hide_sketches_and_fit(des):
    """For screenshots: hide every sketch, iso view, fit."""
    for s in _all_sketches(des):
        s.isVisible = False
    vp = app.activeViewport
    cam = vp.camera
    cam.viewOrientation = adsk.core.ViewOrientations.IsoTopRightViewOrientation
    cam.isFitView = True
    vp.camera = cam
    vp.fit()


def main(fn):
    """run() body: call fn(), print the log; on any exception print it and re-raise (rolls back)."""
    try:
        fn()
        print("\n".join(LOG))
    except Exception:
        print("\n".join(LOG))
        print(traceback.format_exc())
        raise
