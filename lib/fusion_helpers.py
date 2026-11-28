"""fusion_helpers: prepended to every Fusion build script (see ../SKILL.md).

A build script defines DOC (the design's name), then calls these. Every helper works in mm
and model coordinates; the API's cm and sketch space stay inside this file. gate() raises,
so a script that fails a check leaves nothing behind (one fusion_mcp_execute = one undo step).
"""
import math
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


def gate(des, doc_name, first, budget, printed=(), refs=(), allow=(), edited=(), paths=()):
    """Raise unless: the right document; every sketch made here (new_sketch) or passed in `edited`
    fully constrained with no stale curves; the timeline healthy; no timeline item made here left
    with a default name; each printed body the only solid body in its component; no interference;
    each part in `paths` goes in clear (path_check).
    The item `budget` is advisory: going over is logged, not failed.
    allow: names of reference bodies a later, planned group clears (logged, not failed).
    paths: (part, direction[, distance mm]) per part that moves relative to the reference, from the
    plan's Assembly lines; checked against every printed and reference component."""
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
    pcomps = sorted(set(b.parentComponent.name for b in printed))
    rcomps = sorted(set(b.parentComponent.name for b in refs))
    for spec in paths:
        got = path_check(des, [spec[0]], spec[1], spec[2] if len(spec) > 2 else None,
                         refs=rcomps, printed=pcomps, allow=allow, strict=False)
        for part, (d, h) in got.items():
            errs.append("path: %s blocked %.1f mm out along %s: %s" % (part, d, spec[1], h[:4]))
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
def build_group(doc, title, fn, printed=(), refs=(), allow=(), paths=()):
    """The body of a group script: rerunning the last group replaces it; fn(des) builds the
    group's features and returns its item budget; then gate(), group, save. printed and refs
    are component names (printed parts; reference bodies such as envelopes and the scan);
    paths are the plan's Assembly lines as gate() takes them."""
    des = open_design(doc)
    tl = des.timeline
    last = tl.item(tl.count - 1)
    if last.isGroup and last.name == title:
        last.deleteMe(True)
        log("redo: deleted the previous %r group" % title)
    first = des.timeline.count
    budget = fn(des)
    pb = bodies_of(des, printed)
    gate(des, doc, first, budget, printed=pb, refs=bodies_of(des, refs), allow=allow, paths=paths)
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


def _body_diff(a, b):
    """Volumes (cm3) of a - b and b - a, each on fresh temporary copies (booleanOperation edits its
    target). Unlike volume, area or center of mass, this sees a feature that only moves. Private,
    so a script's own body_diff cannot shadow it."""
    t = adsk.fusion.TemporaryBRepManager.get()
    out = []
    for x, y in ((a, b), (b, a)):
        cx, cy = t.copy(x), t.copy(y)
        t.booleanOperation(cx, cy, adsk.fusion.BooleanTypes.DifferenceBooleanType)
        out.append(cx.volume if cx.faces.count else 0.0)
    return out


SAME_BODY = 1e-7      # cm3: a Boolean difference either way at most this means the body did not change


def flex_test(doc, nudges, printed=(), refs=(), with_refs=False):
    """Nudge each (parameter, up[, down]) up, then down (default: the same step the other way;
    None skips it, for a parameter whose mirrored value is not a real size), then all up together;
    recompute; check health, constraints, stale curves and interference among printed parts
    (reference bodies too only if with_refs: a nudged measured size meets a fixed scan by
    construction); and restore. A nudge drives something when some printed body differs from its
    as-built copy by a Boolean difference either way (so a hole that only translates counts); one
    that changes no printed body drives nothing and fails. Restored means every printed body is
    Boolean-equal to its as-built copy again: volume readings jitter across recomputes, so they are
    printed, not compared. Never saves; raises on any failure or when the design does not come back."""
    des = open_design(doc)

    def solids():
        return {(n, b.name): b for n in printed for b in bodies_of(des, (n,)) if b.isSolid}

    def changed(snap):
        """Printed parts whose solids differ from snap: a body gone or added, or a Boolean
        difference either way over SAME_BODY."""
        now = solids()
        out = set(k[0] for k in set(snap) ^ set(now))
        for k in set(snap) & set(now):
            if max(_body_diff(snap[k], now[k])) > SAME_BODY:
                out.add(k[0])
        return sorted(out)

    def state():
        under = ["%s %d" % (s.name, len(under_constrained(s))) for s in _all_sketches(des) if not s.isFullyConstrained]
        under += ["%s: stale curves" % s.name for s in _all_sketches(des) if stale_curves(s)]
        pb = bodies_of(des, printed)
        rb = bodies_of(des, refs) if with_refs else []
        vols = {b.name: round(b.volume, 6) for b in pb}
        for n in printed:
            c = des.allComponents.itemByName(n)
            sb = [b for b in c.bRepBodies if b.isSolid] if c else []
            if len(sb) > 1:
                under.append("%s: %d solid bodies" % (n, len(sb)))
        return dict(bad=unhealthy(des), under=under, hits=interference(des, pb, rb) if pb else [], vols=vols)

    def check(label, snap):
        s = state()
        moved = changed(snap)
        ok = not (s["bad"] or s["under"] or s["hits"]) and bool(moved)
        log("%-28s %s  %s changed %s%s" % (label, "PASS" if ok else "FAIL", s["vols"], moved or "none",
                                           "" if ok else " | %s %s %s%s" % (s["bad"], s["under"], s["hits"],
                                                                            "" if moved else " drives nothing")))
        return ok

    base = state()
    tmp = adsk.fusion.TemporaryBRepManager.get()
    snap = {k: tmp.copy(b) for k, b in solids().items()}     # the as-built bodies, before any nudge
    log("as built: %s; unhealthy %s; under %s; hits %s" % (
        base["vols"], base["bad"] or "none", base["under"] or "none", base["hits"] or "none"))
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
        if not check("%s %s -> %s" % (name, old, val), snap):
            fails.append(name + " up")
        if len(nudge) < 3:
            p.value = 2 * ov - p.value                  # the same step the other way
        elif nudge[2] is not None:
            p.expression = nudge[2]
        if len(nudge) < 3 or nudge[2] is not None:
            des.computeAll()
            if not check("%s %s -> %s (down)" % (name, old, p.expression), snap):
                fails.append(name + " down")
        p.expression = old
        des.computeAll()
    for nudge in nudges:
        des.allParameters.itemByName(nudge[0]).expression = nudge[1]
    des.computeAll()
    if not check("all up together", snap):
        fails.append("combined")
    for name, old in olds.items():
        des.allParameters.itemByName(name).expression = old
    des.computeAll()
    end = state()
    off = changed(snap)
    back = not off
    log("restored: %s (matches as built: %s)" % (end["vols"], back if back else "no, %s differ" % off))
    if fails or not back:
        raise RuntimeError("flex test FAILED: %s%s\n%s" % (fails, "" if back else "; not restored: %s" % off, "\n".join(LOG)))
    log("flex test: PASS")


# ---- assembly path: can each part get to where it sits ----
AXES = {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0), "Z": (0.0, 0.0, 1.0)}


def _unit(direction):
    """(x, y, z) or "+X" / "-Z" (model axes) as a unit tuple."""
    if isinstance(direction, str):
        s = direction.strip().upper()
        sign = -1.0 if s.startswith("-") else 1.0
        return tuple(sign * c for c in AXES[s.lstrip("+-")])
    n = sum(c * c for c in direction) ** 0.5
    if n == 0:
        raise ValueError("path_check: zero direction")
    return tuple(c / n for c in direction)


def _bounds(bodies):
    """((xmin, ymin, zmin), (xmax, ymax, zmax)) in cm around every body."""
    bs = [b.boundingBox for b in bodies]
    return (tuple(min(getattr(x.minPoint, k) for x in bs) for k in "xyz"),
            tuple(max(getattr(x.maxPoint, k) for x in bs) for k in "xyz"))


def _span(box, u):
    """Least and greatest of the box's corners projected on u."""
    lo, hi = box
    v = [x * u[0] + y * u[1] + z * u[2] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    return min(v), max(v)


def _swept(box, w, d):
    """The box together with itself moved d along w."""
    lo, hi = box
    return (tuple(min(lo[i], lo[i] + w[i] * d) for i in range(3)),
            tuple(max(hi[i], hi[i] + w[i] * d) for i in range(3)))


def _meets(a, b, pad=1e-3):
    return all(a[0][i] - pad <= b[1][i] and b[0][i] - pad <= a[1][i] for i in range(3))


def world_bodies(des, comp_names):
    """Solid bodies of the named components where they sit in the assembly: a root-component body
    as it is, any other as its proxy in each occurrence. A component not built yet is skipped."""
    root = des.rootComponent
    out = []
    for n in comp_names:
        c = des.allComponents.itemByName(n)
        if c is None:
            continue
        solids = [b for b in c.bRepBodies if b.isSolid]
        if c == root:
            out += solids
            continue
        occs = root.allOccurrencesByComponent(c)
        for i in range(occs.count):
            out += [b.createForAssemblyContext(occs.item(i)) for b in solids]
    return out


def _path_hits(des, mov, others, allow):
    """Overlaps between a moving part's bodies and the others, matched by body name: Fusion may
    hand a result's bodies back under another assembly path than the proxies passed in."""
    if not others:
        return []
    ii = des.createInterferenceInput(coll(list(mov) + list(others)))
    ii.areCoincidentFacesIncluded = False
    names = set(b.name for b in mov)
    out = []
    for r in des.analyzeInterference(ii):
        a, b = r.entityOne.name, r.entityTwo.name
        if (a in names) == (b in names):            # two others (the gate's business) or the part itself
            continue
        mine, other = (a, b) if a in names else (b, a)
        if other not in allow:
            out.append("%s x %s: %.4f cm3" % (mine, other, r.interferenceBody.volume))
    return out


def _place(occ, t0, w, d):
    m = t0.copy()
    v = m.translation
    v.x, v.y, v.z = v.x + w[0] * d, v.y + w[1] * d, v.z + w[2] * d
    m.translation = v
    occ.transform2 = m


def path_check(des, parts, direction, distance=None, step=2.0, refs=(), printed=(), allow=(),
               expect_block=False, strict=True):
    """Assembly path. Each part in `parts` (a component name with one occurrence) is backed out,
    one part at a time, against `direction`: the way it travels going in ((x, y, z) or "+Y"). At
    the seat and every `step` mm out to `distance` mm, its bodies are checked for interference with
    the bodies of `refs` and of the other `printed` components (component names). distance None
    means until it is clear of everything ahead of it. Bodies named in `allow` are ignored. Each
    move must show in the part's bounding box, or the check raises UNKNOWN (a joint or ground may
    hold it); the occurrence's transform and grounding are restored after each part. A step skips
    an obstacle when the part's wall plus the obstacle, measured along the path, is thinner than
    the step. Returns {part: (mm out at the first block, hits)}; raises on a block when `strict`.
    expect_block (a negative test): raises unless every part blocks."""
    u = _unit(direction)
    w = (-u[0], -u[1], -u[2])                        # the way out
    root = des.rootComponent
    blocked = {}
    for name in parts:
        comp = des.allComponents.itemByName(name)
        if comp is None:
            raise RuntimeError("path_check: no component %r" % name)
        occs = root.allOccurrencesByComponent(comp)
        if occs.count != 1:
            raise RuntimeError("path_check: %s has %d occurrences, expected one" % (name, occs.count))
        occ = occs.item(0)
        mov = [b.createForAssemblyContext(occ) for b in comp.bRepBodies if b.isSolid]
        if not mov:
            raise RuntimeError("path_check: %s has no solid body" % name)
        others = world_bodies(des, list(refs) + [p for p in printed if p != name])
        same = set(b.name for b in mov) & set(b.name for b in others)
        if same:
            raise RuntimeError("path_check: %s shares body names %s with what it meets; hits are "
                               "matched by name, so rename them" % (name, sorted(same)))
        seat = _bounds(mov)
        boxes = [(b, _bounds([b])) for b in others]
        far = _bounds(mov + others)
        reach = sum((far[1][i] - far[0][i]) ** 2 for i in range(3)) ** 0.5 + 1.0
        ahead = [bb for b, bb in boxes if _meets(_swept(seat, w, reach), bb)]
        back = _span(seat, w)[0]
        clear = (max([_span(bb, w)[1] for bb in ahead] + [back]) - back) * 10 + step     # mm
        dist = clear if distance is None else distance
        if distance is not None and distance < clear:
            log("path %s: %g mm stops %.1f mm short of clear" % (name, distance, clear - distance))
        path = [(b, bb) for b, bb in boxes if _meets(_swept(seat, w, cm(dist)), bb)]
        n = max(1, int(math.ceil(dist / step - 1e-9)))
        stops = [0.0] + [min(dist, i * step) for i in range(1, n + 1)]
        t0 = occ.transform2
        grounded = occ.isGrounded
        hit = None
        try:
            if grounded:
                occ.isGrounded = False
            for d in stops:
                _place(occ, t0, w, cm(d))
                now = _bounds(mov)
                want = [[seat[k][i] + w[i] * cm(d) for i in range(3)] for k in (0, 1)]
                if any(abs(now[k][i] - want[k][i]) > 1e-4 for k in (0, 1) for i in range(3)):
                    raise RuntimeError("path_check UNKNOWN: %s did not move as set at %g mm (a joint or "
                                       "ground may hold it); nothing was tested" % (name, d))
                near = [b for b, bb in path if _meets(now, bb)]
                hits = _path_hits(des, mov, near, allow) if near else []
                if hits:
                    hit = (d, hits)
                    break
        finally:
            occ.transform2 = t0
            if grounded:
                occ.isGrounded = True
        if any(abs(a - b) > 1e-4 for k in (0, 1) for a, b in zip(_bounds(mov)[k], seat[k])):
            raise RuntimeError("path_check: %s not restored to its seat" % name)
        if hit:
            blocked[name] = hit
            log("path %-16s in along %s: BLOCKED %.1f mm out%s: %s" % (
                name, direction, hit[0], " (seated: gate() territory)" if hit[0] == 0 else "", hit[1][:4]))
        else:
            log("path %-16s in along %s: clear over %.1f mm (%d stops, %d bodies near the path)" % (
                name, direction, dist, len(stops), len(path)))
    if expect_block:
        missed = [p for p in parts if p not in blocked]
        if missed:
            raise RuntimeError("path_check negative test FAILED: %s not blocked; the check is blind\n%s" % (
                missed, "\n".join(LOG)))
        log("path check negative test: PASS (blocked as expected)")
    elif blocked and strict:
        raise RuntimeError("PATH CHECK FAILED: %s\n%s" % (sorted(blocked), "\n".join(LOG)))
    return blocked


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
