
# ---- elspi-hmi-enclosure-v2: mm display units, plain-mm dimension expressions, save, export ----
import os
import re

DOC = "elspi-hmi-enclosure-v2"
OUT = r"C:\path\to\exports"          # a folder on the machine running Fusion
NUM_IN = re.compile(r"^\s*(-?[0-9.]+(?:e-?[0-9]+)?)\s*in\s*$")


def build():
    des = open_design(DOC)
    um = des.fusionUnitsManager
    um.distanceDisplayUnits = adsk.fusion.DistanceUnits.MillimeterDistanceUnits
    n = 0
    before = {}
    for b in ("Tray", "PiBox"):
        before[b] = des.allComponents.itemByName(b).bRepBodies.itemByName(b).volume
    for p in des.allParameters:
        m = NUM_IN.match(p.expression)
        if m:
            p.expression = "%.6g mm" % (float(m.group(1)) * 25.4)
            n += 1
    des.computeAll()
    left = [p.name + "=" + p.expression for p in des.allParameters if " in" in p.expression]
    log("display units mm; %d plain-inch expressions rewritten in mm; inch expressions left: %s" % (n, left or "none"))
    for b in ("Tray", "PiBox"):
        v = des.allComponents.itemByName(b).bRepBodies.itemByName(b).volume
        if abs(v - before[b]) > 1e-6:
            raise RuntimeError("%s volume moved %.6f -> %.6f" % (b, before[b], v))
    if unhealthy(des):
        raise RuntimeError("unhealthy: %s" % unhealthy(des))
    app.activeDocument.save("mm display units; dimensions in mm")
    em = des.exportManager
    for c in ("Tray", "PiBox"):
        body = des.allComponents.itemByName(c).bRepBodies.itemByName(c)
        fn = os.path.join(OUT, "elspi-hmi-v2-%s.3mf" % c.lower())
        em.execute(em.createC3MFExportOptions(body, fn))
        log("exported", fn, "%.3f cm3" % body.volume)
    ver = app.activeDocument.dataFile.versionNumber
    log("saved as version", ver)


def run(_context: str):
    main(build)
