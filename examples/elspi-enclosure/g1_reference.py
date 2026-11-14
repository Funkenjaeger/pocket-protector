
# ---- elspi-hmi-enclosure-v2, group 1: Reference (not printed): measured envelope + scan mesh ----
DOC = "elspi-hmi-enclosure-v2"
# The scan as a binary STL in the design frame, at a path on the machine running Fusion.
MESH = r"C:\path\to\elspi_hmi-scan.stl"
PCX, PCY = 117.1, 70.95
BOSSES = [(4.65, 137.5), (229.2, 136.4), (228.85, 3.8), (3.96, 4.85)]
BOXES = [  # name, x0, y0, z0, x1, y1, z1 (mm, scan frame); measured, so dumb geometry by design
    ("panel", PCX - 118, PCY - 72, 0, PCX + 118, PCY + 72, 8.35),
    ("speaker L", 43.5, 113.1, 8.35, 74.6, 134.6, 16.0),
    ("speaker R", 161.0, 111.0, 8.35, 192.0, 132.5, 16.0),
    ("Pi stack", 61.7, 22.2, 8.35, 159.7, 79.8, 43.1),
    ("HDMI adapter", 117.5, 79.0, 8.35, 140.0, 90.5, 24.0),
    ("terminal plug", 159.2, 44.5, 36.0, 176.0, 63.0, 47.0),
    ("edge part -X", -1.5, 61.0, 8.35, 11.0, 77.0, 14.5),
    ("edge part +X", 220.5, 27.8, 8.35, 233.0, 34.2, 12.9),
    ("small part 1", 226, 51.8, 8.35, 234.5, 62.2, 10.8),
    ("small part 2", 77.5, 92, 8.35, 88.5, 101.5, 11.9),
    ("small part 3", 90, 120.5, 8.35, 98.5, 128.5, 11.8),
    ("small part 4", 138, 120.5, 8.35, 146.5, 128.5, 11.9),
]
CYLS = [("panel boss %d" % (i + 1), x, y, 2.7, 8.35, 12.2) for i, (x, y) in enumerate(BOSSES)] + [
    ("HAT capacitor", 105.98, 54.16, 6.2, 36.1, 50.3)]


def build():
    des = open_design(DOC)
    root = des.rootComponent
    first = des.timeline.count
    occ = root.occurrences.addNewComponent(adsk.core.Matrix3D.create())
    R = occ.component
    R.name = "Reference (not printed)"
    tbm = adsk.fusion.TemporaryBRepManager.get()
    bf = R.features.baseFeatures.add()
    bf.name = "measured envelope and scan"
    bf.startEdit()
    X, Y = adsk.core.Vector3D.create(1, 0, 0), adsk.core.Vector3D.create(0, 1, 0)
    for n, x0, y0, z0, x1, y1, z1 in BOXES:
        obb = adsk.core.OrientedBoundingBox3D.create(P((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), X, Y,
                                                     cm(x1 - x0), cm(y1 - y0), cm(z1 - z0))
        R.bRepBodies.add(tbm.createBox(obb), bf).name = n
    for n, x, y, r, z0, z1 in CYLS:
        R.bRepBodies.add(tbm.createCylinderOrCone(P(x, y, z0), cm(r), P(x, y, z1), cm(r)), bf).name = n
    meshes = R.meshBodies.add(MESH, adsk.fusion.MeshUnits.MillimeterMeshUnit, bf)
    bf.finishEdit()
    m = R.meshBodies.item(0)
    m.name = "scan (elspi_hmi-aligned)"
    bb = m.boundingBox
    log("mesh: %s, X %.2f..%.2f Y %.2f..%.2f Z %.2f..%.2f" % (
        m.name, bb.minPoint.x * 10, bb.maxPoint.x * 10, bb.minPoint.y * 10, bb.maxPoint.y * 10,
        bb.minPoint.z * 10, bb.maxPoint.z * 10))
    for want, got in ((-1.57, bb.minPoint.x * 10), (235.41, bb.maxPoint.x * 10), (50.29, bb.maxPoint.z * 10)):
        if abs(want - got) > 0.05:
            raise RuntimeError("mesh landed off the scan frame: %.2f vs %.2f" % (got, want))
    m.isLightBulbOn = False
    log("reference bodies: %d B-rep + %d mesh (mesh hidden)" % (R.bRepBodies.count, R.meshBodies.count))
    gate(des, DOC, first, 3)
    group(des, first, "Reference (not printed): envelope + scan")
    app.activeDocument.save("reference: measured envelope and scan mesh")
    log("saved; timeline items: %d" % des.timeline.count)


def run(_context: str):
    main(build)
