
# ---- elspi-hmi-enclosure-v2: shared lookups for the part scripts ----
DOC = "elspi-hmi-enclosure-v2"
DECK_BOT = "(spkTop + deckGap)"
DECK_TOP = "(spkTop + deckGap + deckT)"
BOX_IN = "(stackTop + capClr)"
BOX_TOP = "(stackTop + capClr + boxTopT)"
PANEL = (117.1 - 118, 70.95 - 72, 117.1 + 118, 70.95 + 72)
BOX = (52, 0, 180, 114)
SCREWS = [(58, 6), (174, 6), (174, 108), (58, 108)]
TOL = 1e-4                # cm


def skel():
    return adsk.fusion.Design.cast(app.activeProduct).rootComponent.sketches.itemByName("layout")


def near(p, x, y):
    return abs(p.x - cm(x)) < TOL and abs(p.y - cm(y)) < TOL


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


def skel_point(x, y):
    for p in skel().sketchPoints:
        if near(p.geometry, x, y):
            return p
    raise RuntimeError("skeleton point (%g, %g) not found" % (x, y))


def construct(entities, flag=True):
    for e in entities:
        e.isConstruction = flag
    return entities


def line_at(lines, x=None, y=None):
    """The vertical line at model x, or the horizontal line at model y, among sketch lines."""
    for ln in lines:
        a, b = ln.startSketchPoint.geometry, ln.endSketchPoint.geometry
        if x is not None and abs(a.x - cm(x)) < TOL and abs(b.x - cm(x)) < TOL:
            return ln
        if y is not None and abs(a.y - cm(y)) < TOL and abs(b.y - cm(y)) < TOL:
            return ln
    raise RuntimeError("no line at x=%s y=%s" % (x, y))


def sig(p):
    bb = p.boundingBox
    return tuple(round(v, 5) for v in (bb.minPoint.x, bb.minPoint.y, bb.maxPoint.x, bb.maxPoint.y,
                                       p.areaProperties().area))


def profiles_except(sk, used):
    s = set(sig(p) for p in used)
    return [p for p in sk.profiles if sig(p) not in s]
