"""Negative test for path_check(): a design that passes the seated interference check but cannot be
assembled must report a hit, and the same part on a clear path must not.

Run with:  tools/fx.py build tests/path_check_test.py

It opens a new, unsaved design of its own and closes it without saving, so it never touches an open
design. It still runs in the live Fusion window: the new tab shows for the seconds the test takes.

Fixture (mm): a rack post 20 x 20 x 100 and, beside it, a tray plate whose side rib sits behind the
post. Seated, nothing touches. The tray going in from the front (+Y) drags its rib through the post,
first overlapping it 10 mm out, so with 2 mm steps the first block is 12 mm out. Dropped in from
above (-Z), it is clear.
"""
import adsk.core
import adsk.fusion

STEP = 2.0


def _box(lo, hi):
    c = adsk.core.Point3D.create(*(cm((a + b) / 2.0) for a, b in zip(lo, hi)))
    obb = adsk.core.OrientedBoundingBox3D.create(
        c, adsk.core.Vector3D.create(1, 0, 0), adsk.core.Vector3D.create(0, 1, 0),
        cm(hi[0] - lo[0]), cm(hi[1] - lo[1]), cm(hi[2] - lo[2]))
    return adsk.fusion.TemporaryBRepManager.get().createBox(obb)


def _part(root, name, boxes):
    """A component holding one solid: the union of `boxes`, added as one base feature."""
    occ = root.occurrences.addNewComponent(adsk.core.Matrix3D.create())
    comp = occ.component
    comp.name = name
    body = _box(*boxes[0])
    for lo, hi in boxes[1:]:
        adsk.fusion.TemporaryBRepManager.get().booleanOperation(
            body, _box(lo, hi), adsk.fusion.BooleanTypes.UnionBooleanType)
    bf = comp.features.baseFeatures.add()
    bf.startEdit()
    comp.bRepBodies.add(body, bf)
    bf.finishEdit()
    bf.name = name + " box"
    comp.bRepBodies.item(0).name = name + " body"
    return occ


def test():
    doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    try:
        des = adsk.fusion.Design.cast(app.activeProduct)
        des.designType = adsk.fusion.DesignTypes.ParametricDesignType
        des.fusionUnitsManager.distanceDisplayUnits = adsk.fusion.DistanceUnits.MillimeterDistanceUnits
        root = des.rootComponent
        _part(root, "Post", [((0, 0, 0), (20, 20, 100))])
        tray = _part(root, "Tray", [((22, 0, 10), (122, 100, 14)),       # plate, 2 mm clear of the post
                                    ((12, 30, 10), (24, 40, 14))])       # side rib behind the post
        des.computeAll()

        seated = interference(des, world_bodies(des, ["Tray"]), world_bodies(des, ["Post"]))
        if seated:
            raise RuntimeError("fixture: seated tray already interferes: %s" % seated)
        log("seated interference: none (the seated check passes this design)")
        before = _bounds(world_bodies(des, ["Tray"]))

        got = path_check(des, ["Tray"], "+Y", step=STEP, refs=["Post"], expect_block=True)
        d, hits = got["Tray"]
        if not (10.0 < d <= 10.0 + STEP) or not any("Post body" in h for h in hits):
            raise RuntimeError("negative case: blocked at %g mm by %s, expected (10, %g] by Post body"
                               % (d, hits, 10.0 + STEP))
        log("negative case: PASS, blocked %g mm out by %s" % (d, hits))

        if path_check(des, ["Tray"], "-Z", step=STEP, refs=["Post"]):
            raise RuntimeError("positive case: dropping in from above reported a block")
        log("positive case: PASS, clear from above")

        after = _bounds(world_bodies(des, ["Tray"]))
        if not tray.isValid or any(abs(a - b) > 1e-6 for k in (0, 1) for a, b in zip(after[k], before[k])):
            raise RuntimeError("tray not back at its seat")
        log("tray restored to its seat")
    finally:
        doc.close(False)


def run(_context: str):
    main(test)
