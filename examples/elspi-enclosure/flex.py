
# ---- elspi-hmi-enclosure-v2: flex test (nudge, rebuild, check, restore; never saves) ----
DOC = "elspi-hmi-enclosure-v2"
NUDGES = [("panelW", "240 mm"), ("stackTop", "53.3 mm"), ("vesaPitch", "75 mm"), ("wallT", "3 mm"),
          ("boxW", "132 mm"), ("screwInset", "8 mm")]   # skeleton dimensions: box width, screw points


def all_sketches(des):
    out = []
    for c in des.allComponents:
        out += list(c.sketches)
    return out


def state(des):
    tray = des.allComponents.itemByName("Tray").bRepBodies.itemByName("Tray")
    box = des.allComponents.itemByName("PiBox").bRepBodies.itemByName("PiBox")
    refs = list(des.allComponents.itemByName("Reference (not printed)").bRepBodies)
    under = ["%s %s" % (s.name, len(under_constrained(s))) for s in all_sketches(des) if under_constrained(s)]
    under += ["%s: stale curves" % s.name for s in all_sketches(des) if stale_curves(s)]
    return dict(bad=unhealthy(des), under=under, hits=interference(des, [tray, box], refs),
                tray=tray.volume, box=box.volume, bbt=tray.boundingBox, bbb=box.boundingBox)


def mm(bb):
    return "X %.1f..%.1f Y %.1f..%.1f Z %.1f..%.1f" % tuple(v * 10 for v in (
        bb.minPoint.x, bb.maxPoint.x, bb.minPoint.y, bb.maxPoint.y, bb.minPoint.z, bb.maxPoint.z))


def build():
    des = open_design(DOC)
    up = des.allParameters
    base = state(des)
    log("as built: tray %.3f, box %.3f cm3; unhealthy %s; under %s; hits %s" % (
        base["tray"], base["box"], base["bad"] or "none", base["under"] or "none", base["hits"] or "none"))
    fails = []
    for name, val in NUDGES:
        p = up.itemByName(name)
        old = p.expression
        p.expression = val
        des.computeAll()
        s = state(des)
        ok = not (s["bad"] or s["under"] or s["hits"])
        log("%-9s %s -> %-7s %s  tray %.3f box %.3f | tray %s | box %s%s" % (
            name, old, val, "PASS" if ok else "FAIL", s["tray"], s["box"], mm(s["bbt"]), mm(s["bbb"]),
            "" if ok else " | %s %s %s" % (s["bad"], s["under"], s["hits"])))
        if not ok:
            fails.append(name)
        p.expression = old
        des.computeAll()
    end = state(des)
    log("restored: tray %.3f, box %.3f cm3 (match as built: %s)" % (
        end["tray"], end["box"], abs(end["tray"] - base["tray"]) < 1e-6 and abs(end["box"] - base["box"]) < 1e-6))
    tl = des.timeline
    total = 0
    for i in range(tl.count):
        t = tl.item(i)
        n = t.count if t.isGroup else 1
        total += n
        log("  %-45s %d" % (t.name, n))
    log("timeline items in all: %d (v8: 110)" % total)
    log("flex test: %s" % ("PASS" if not fails else "FAIL: %s" % fails))


def run(_context: str):
    main(build)
